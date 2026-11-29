# -*- coding: utf-8 -*-
"""包内 import 冒烟判据：**每条产品路径在包里至少被 import 达成一次**。

派工依据（Chief 2026-11-16，W4 发布阻塞）：
发布包里 `tools\\reports` 只有 7 个 .py（源码树 52 个），而包内
`gen_reports.py:44` / `gen_settle_reports.py:60` 在**模块级** `import proj_summary`，
`proj_summary.py` 不在包里 → 用户一点报表就 `No module named 'proj_summary'`。
而 67 项门禁全绿：`release_selftest` 验的是取费、项目列表、编辑历史——
**报表出件这条路，在包内从来没被 import 过一次**。

这是「判据对象不在」的第三种形态：不是对象不存在，也不是对象变了样，
是**这条路根本没被走过**。

判据两条：
  ① 冒烟：包内每个 `tools\\reports\\*.py` 在子进程里 import 一次，任一 ImportError → FAIL
  ② 覆盖：登记「产品路径 → 入口模块」，每条路径至少有一个入口在包内存在且可 import
     （路径表用 PATHWAYS 声明；新增路径时必须登记，否则未被覆盖的路径 100% 静默）

为什么用子进程：`caliber_profile` 一 import 就会切到 LibreOffice 的解释器（lo_uno），
把相对路径弄坏；子进程隔离能让这种副作用只死在那一个进程里。
环境里先设 `LO_REEXEC=1` 抑制那次重启（与文书 chk_caliber_freshness 同一处理）。

用法：
    python tools\\qa\\package_import_gate.py                 # 默认 release\\
    python tools\\qa\\package_import_gate.py --pkg <dir>
退出码：0 PASS / 1 FAIL / 2 用法错误
"""
import argparse
import glob
import os
import subprocess
import sys

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_PKG = os.path.join(WS, "release")

# 产品路径 → 入口模块（相对 <pkg>\tools）。新增路径必须登记，
# 不登记就等于「这条路径在包里没被走过，且没人知道」。
PATHWAYS = {
    "报表出件·通用": ["reports.gen_reports"],
    "报表出件·结算": ["reports.gen_settle_reports"],
    "报表出件·口径册": ["reports.gen_caliber_reports"],
    "口径定义": ["reports.caliber_profile"],
    "口径校验": ["reports.verify_caliber"],
    "汇总行取数": ["reports.proj_summary"],
    "表-05 抬头填数": ["reports.fill_t05_header"],
    "编辑留痕": ["reports.gen_edit_diff"],
    "取费引擎": ["cli"],
    "v1 编制台": ["web.v1_workbench"],
    "工程模型": ["model.project"],
}

SNIPPET = "import importlib, sys; importlib.import_module(sys.argv[1])"
REQUIRED_ASSETS = (
    "tools/web/v1_workbench.py",
    "tools/model/project.py",
    "out/sjms_quota.sqlite",
    "out/samples/v1_import_sample.xls",
)


def _py_files(pkg):
    root = os.path.join(pkg, "tools", "reports")
    if not os.path.isdir(root):
        return []
    return sorted(glob.glob(os.path.join(root, "*.py")))


def _try_import(pkg, modname, timeout=90):
    """在子进程里 import 一个模块。返回 (ok, err)。"""
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["LO_REEXEC"] = "1"          # 抑制 caliber_profile 触发的 LibreOffice 解释器重启
    env["JXJIA_WS"] = pkg           # 包内相对路径以包为根
    paths = [os.path.join(pkg, "tools"), pkg, os.path.join(pkg, "tools", "reports")]
    env["PYTHONPATH"] = os.pathsep.join(paths + [env.get("PYTHONPATH", "")]).strip(os.pathsep)
    try:
        r = subprocess.run([sys.executable, "-c", SNIPPET, modname],
                           cwd=pkg, capture_output=True, text=True,
                           encoding="utf-8", errors="ignore", env=env, timeout=timeout)
    except subprocess.TimeoutExpired:
        return False, "import 超时（%ds）" % timeout
    if r.returncode == 0:
        return True, ""
    tail = (r.stderr or r.stdout or "").strip().splitlines()
    return False, (tail[-1][:200] if tail else "rc=%d" % r.returncode)


def check(pkg=None):
    pkg = pkg or DEFAULT_PKG
    if not os.path.isdir(pkg):
        return {"status": "UNVER", "detail": "包目录不存在：%s" % pkg,
                "cmd": "package_import_gate.check()", "obs": {}}

    missing = []
    for rel in REQUIRED_ASSETS:
        path = os.path.join(pkg, rel.replace("/", os.sep))
        if not os.path.isfile(path):
            missing.append("%s（%s）" % (rel, path))
    if missing:
        return {"status": "FAIL",
                "detail": "缺 v1 必需资产（import 冒烟前拒绝）：%s" % "；".join(missing),
                "cmd": "python tools\\qa\\package_import_gate.py",
                "obs": {"smoke": [], "pathways": [],
                        "pkg_reports_py": 0, "src_reports_py": 0,
                        "missing_assets": missing}}

    py = _py_files(pkg)
    src_py = sorted(glob.glob(os.path.join(WS, "tools", "reports", "*.py")))
    smoke, bad = [], []
    for fp in py:
        mod = os.path.splitext(os.path.basename(fp))[0]
        if mod.startswith("_"):
            continue
        ok, err = _try_import(pkg, "reports." + mod)
        smoke.append({"mod": mod, "ok": ok, "err": err})
        if not ok:
            bad.append("reports/%s.py: %s" % (mod, err))

    # ② 产品路径覆盖
    cover, miss_path = [], []
    for label, mods in PATHWAYS.items():
        hits = []
        for m in mods:
            base = os.path.join(pkg, "tools", *m.split(".")) + ".py"
            if not os.path.isfile(base):
                continue
            ok, err = _try_import(pkg, m)
            hits.append({"mod": m, "ok": ok, "err": err})
        cov = any(h["ok"] for h in hits)
        cover.append({"路径": label, "入口": mods, "覆盖": cov})
        if not cov:
            why = "；".join("%s: %s" % (h["mod"], h["err"]) for h in hits if not h["ok"]) or "入口文件不在包内"
            miss_path.append("%s（%s）" % (label, why))

    detail_bits = ["包内 tools\\reports: %d 个 .py（源码树 %d 个）" % (len(py), len(src_py))]
    if miss_path:
        detail_bits.append("未覆盖的产品路径 %d/%d：%s"
                           % (len(miss_path), len(PATHWAYS), "；".join(miss_path[:3])))
    if bad:
        detail_bits.append("import 失败 %d 个：%s" % (len(bad), "；".join(bad[:3])))

    status = "FAIL" if (bad or miss_path) else "PASS"
    return {"status": status, "detail": "；".join(detail_bits),
            "cmd": "python tools\\qa\\package_import_gate.py",
            "obs": {"smoke": smoke, "pathways": cover,
                    "pkg_reports_py": len(py), "src_reports_py": len(src_py)}}


def main(argv=None):
    ap = argparse.ArgumentParser(description="包内 import 冒烟判据")
    ap.add_argument("--pkg", default=None)
    ap.add_argument("--json", default=None)
    a = ap.parse_args(argv)
    r = check(a.pkg)
    print("== 包内 import 冒烟 ==")
    print("PKG_IMPORT=%s  %s" % (r["status"], r["detail"]))
    for s in (r["obs"].get("smoke") or []):
        print("   %-28s %s" % (s["mod"], "OK" if s["ok"] else "FAIL: " + s["err"][:90]))
    for c in (r["obs"].get("pathways") or []):
        print("   [%s] %-14s %s" % ("OK" if c["覆盖"] else "--", c["路径"], ",".join(c["入口"])))
    if a.json:
        import json
        outp = a.json if os.path.isabs(a.json) else os.path.join(WS, a.json)
        os.makedirs(os.path.dirname(outp), exist_ok=True)
        with open(outp, "w", encoding="utf-8") as fh:
            json.dump(r, fh, ensure_ascii=False, indent=1)
        print("   落盘：%s" % outp)
    return 1 if r["status"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
