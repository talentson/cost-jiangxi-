# -*- coding: utf-8 -*-
"""权威基线采样（2026-11-18 版）：私有 basetemp + 跑前跑后指纹。

两个必须避开的东西（都是 11:18–11:22 实测踩到的）：
  ① **共享 basetemp**：`D:\\dsh\\pytest_tmp` 被两个人同时跑时，pytest 启动会清空它，
     把另一个进程正在用的 tmp_path 删掉 → 出现 `项目不存在（先 init）`、
     `恒等式不闭合却落表` 这类**假红**（单跑全绿）。故本脚本用私有 basetemp。
  ② **跑中被改**：跑前跑后各取一次 (路径, mtime, size) 指纹，不一致即 UNSTABLE，不采信。

用法：python tools\\qa\\stable_baseline.py
产物：out\\qa\\baseline_<ts>.json / .txt
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import subprocess
import sys
import time
from datetime import datetime

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PY = r"D:\工作\audit\.venv\Scripts\python.exe"
QA = os.path.join(WS, "out", "qa")
WATCH = ("tools", "tests", "out")


def fingerprint() -> dict:
    fp = {}
    for top in WATCH:
        root = os.path.join(WS, top)
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames
                           if d not in ("__pycache__", ".git", "pytest_tmp",
                                        "pytest_tmp_lc_112100")]
            # out\qa 与 tools\qa 都是**我自己的**复核产物/脚本目录：不排除的话
            # 「我自己写缺陷清单 / 改复核脚本」会被记成「跑中有人改树」→ 永远 UNSTABLE。
            rel = os.path.relpath(dirpath, WS).replace("\\", "/")
            if rel.startswith("out/qa") or rel == "tools/qa":
                dirnames[:] = []
                continue
            for fn in filenames:
                if not fn.endswith((".py", ".json", ".md", ".csv")):
                    continue
                p = os.path.join(dirpath, fn)
                try:
                    st = os.stat(p)
                except OSError:
                    continue
                fp[os.path.relpath(p, WS)] = "%d|%d" % (int(st.st_mtime), st.st_size)
    return fp


def diff(a: dict, b: dict) -> list:
    out = []
    for k in sorted(set(a) | set(b)):
        if a.get(k) != b.get(k):
            out.append(k)
    return out


def collect_list(basetemp: str) -> dict:
    """采集清单：`pytest tests --co`，**不带 `-q`**（本仓 addopts 已有 -q，
    再加就是 -qq，采集清单会被吞成 0 条——见 README 第 0 条之三）。"""
    cp = subprocess.run([PY, "-m", "pytest", "tests", "--co", "--basetemp=" + basetemp],
                        capture_output=True, text=True, encoding="utf-8",
                        errors="replace", env=dict(os.environ, PYTHONUTF8="1"),
                        cwd=WS)
    lines = [l.strip() for l in (cp.stdout or "").splitlines() if l.strip()]
    items = [l for l in lines if "::" in l and not l.startswith("=")]
    per = {}
    for it in items:
        f = it.split("::")[0]
        per[f] = per.get(f, 0) + 1
    return {"rc": cp.returncode, "total": len(items),
            "per_file": dict(sorted(per.items())), "items": items}


def main() -> int:
    os.makedirs(QA, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    txt = os.path.join(QA, "baseline_%s.txt" % ts)
    js = os.path.join(QA, "baseline_%s.json" % ts)
    bt = r"D:\dsh\pytest_tmp_base_%s" % ts
    fp0 = fingerprint()
    t0 = datetime.now()
    env = dict(os.environ, PYTHONUTF8="1", TEMP=r"D:\dsh\_tmp", TMP=r"D:\dsh\_tmp")
    # 不要在这里再加 `-q`：pyproject.toml 的 [tool.pytest.ini_options].addopts 已经是 `-q`，
    # 再加一个就是 `-qq`——**终端汇总行会被静默**（实测：只剩进度点，没有
    # "282 passed, 2 skipped in 210s"）。Chief 11:13 那次「抓不到汇总行数字」就是这个原因。
    cp = subprocess.run([PY, "-m", "pytest", "tests", "--basetemp=" + bt],
                        capture_output=True, text=True, encoding="utf-8", errors="replace",
                        env=env, cwd=WS)
    t1 = datetime.now()
    fp1 = fingerprint()
    changed = diff(fp0, fp1)
    lines = [l for l in (cp.stdout or "").splitlines() if l.strip()]
    summary = lines[-1] if lines else ""
    # 基线 = 汇总行 + 逐条清单 + 时刻（README 第 0 条之四），三者一起出
    col = collect_list(bt + "_co")
    body = io.StringIO()
    body.write("RUN_AT_START %s\nRUN_AT_END %s\nBASETEMP %s\nRC %d\n"
               % (t0.strftime("%Y-%m-%d %H:%M:%S"), t1.strftime("%Y-%m-%d %H:%M:%S"),
                  bt, cp.returncode))
    body.write("SUMMARY %s\n" % summary)
    body.write("CHANGED_DURING_RUN %d\n" % len(changed))
    for c in changed[:60]:
        body.write("  %s\n" % c)
    body.write("\n---- pytest stdout ----\n%s\n---- stderr ----\n%s\n"
               % (cp.stdout, cp.stderr))
    with io.open(txt, "w", encoding="utf-8") as f:
        f.write(body.getvalue())
    stable = len(changed) == 0
    verdict = ("BASELINE=PASS" if cp.returncode == 0 else "BASELINE=FAIL") \
        if stable else "BASELINE=UNSTABLE"
    with io.open(js, "w", encoding="utf-8") as f:
        json.dump({"run_at_start": t0.isoformat(), "run_at_end": t1.isoformat(),
                   "basetemp": bt, "rc": cp.returncode, "summary": summary,
                   "stable": stable, "changed_during_run": changed,
                   "verdict": verdict, "txt": os.path.basename(txt),
                   "collected_total": col["total"],
                   "collected_per_file": col["per_file"],
                   "collected_items": col["items"]},
                  f, ensure_ascii=False, indent=2)
    print("SUMMARY %s" % summary)
    print("COLLECTED %d 条 / %d 文件" % (col["total"], len(col["per_file"])))
    print("RC %d  CHANGED %d  %s" % (cp.returncode, len(changed), verdict))
    print("产物 %s / %s" % (os.path.basename(txt), os.path.basename(js)))
    return 0 if (stable and cp.returncode == 0) else 1


if __name__ == "__main__":
    raise SystemExit(main())
