# -*- coding: utf-8 -*-
"""`fee_result` 取数写法判据：混着两代记录的表，必须按代取数。

派工依据（Chief 2026-11-16 / 数据侧自查 01 §44.2）：
`fee_result` 同一工程里**混着两代记录**——
  · 不留下浮键的旧代行：`total` 是**下浮前**（×0.945 后才等于 `project_summary.工程总造价`，差 5.5%）
  · 带下浮键的新代行：`total` **已等于**汇总总造价

现场（数据侧自查，2026-11-16 18:48）：全树读 `fee_result` 的产品代码 7 处、**一处都没取错**，
但混用了 3 种写法，而且**没有任何判据守着这些写法**，靠的是当初写的人记得。

允许的取数形态（任一即可）：
  ① `order by id desc limit 1` / `order by rowid desc limit 1`   —— 取最新一行
  ② `last_log_id is not null`                                    —— 要两行算差时按日志区间过滤
  ③ `where regime='2013' order by id desc limit 1`               —— 带条件取最新
  ④ 全表扫 + 按「下浮」键过滤（判据脚本用，明确只取带下浮的）
不允许：
  ✗ `select ... from fee_result` 既无 order by/limit、也无 last_log_id 过滤 → 会取到旧代

用法：
    python tools\\qa\\fee_result_reader_gate.py
退出码：0 PASS / 1 FAIL / 2 用法错误
"""
import argparse
import glob
import os
import re

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

ALLOW_PATTERNS = [
    (r"order\s+by\s+(id|rowid)\s+desc\s+limit\s+1", "取最新一行"),
    (r"last_log_id\s+is\s+not\s+null", "按日志区间过滤"),
    (r"下浮", "按带下浮键过滤（判据脚本）"),
]
# 扫描范围：产品代码。tests 里读库不影响产品行为，但也在意——出问题一样是判据取错代。
SCAN_DIRS = ("tools",)
SKIP_DIRS = ("__pycache__", ".git", "node_modules", "_tmp", "pylibs", "_bak")

# 产品代码前缀：这里的取数**必须**按代（取最新一行 / 按日志区间 / 按带下浮键过滤）。
# 其余（tools/real/、tools/qa/、make_release 的体检段）是**审计/证明/体检脚本**，
# 它们的用途就是「故意遍历全表去比较两代、扫值域、查 typeof」——按代取数反而不对。
PRODUCT_PREFIX = ("tools/cli.py", "tools/reports/", "tools/engine/",
                  "tools/web/", "tools/interface/")


def _is_product(rel):
    r = rel.replace("\\", "/")
    return any(r.startswith(p) or r == p for p in PRODUCT_PREFIX)


def _iter_py():
    for d in SCAN_DIRS:
        base = os.path.join(WS, d)
        if not os.path.isdir(base):
            continue
        for b, dirs, files in os.walk(base):
            dirs[:] = [x for x in dirs if x not in SKIP_DIRS and not x.startswith("_bak")]
            for f in files:
                if f.endswith(".py") and not f.startswith("_bak") and "_bak_" not in f:
                    yield os.path.join(b, f)


def _rel(p):
    try:
        return os.path.relpath(p, WS).replace("\\", "/")
    except ValueError:
        return os.path.abspath(p)


def scan():
    """返回 (ok, bad, total)。窗口取 ±6 行以覆盖跨行 SQL。"""
    ok, bad = [], []
    n = 0
    for fp in _iter_py():
        try:
            content = open(fp, encoding="utf-8-sig", errors="replace").read()
            lines = content.splitlines()
        except OSError:
            continue
        # 有的产品代码在 **Python 侧**按日志区间过滤（表-14 要取多行算差），SQL 里看不到 where。
        # 只要文件里确实有 `last_log_id is not null`，`order by id` 的多行取数就算按代取数。
        has_log_filter = bool(re.search(r"last_log_id\s+is\s+not\s+null", content, re.I))
        for i, line in enumerate(lines):
            if "fee_result" not in line:
                continue
            # 只看像 SQL 的行（含 select/from/insert/create/table_info 等）
            low = line.lower()
            if not re.search(r"\b(from|select|insert|update|delete|table_info|pragma)\b", low):
                continue
            if re.search(r"\b(insert|update|delete|create)\b", low):
                continue                     # 写入不算取数
            if "table_info" in low or "pragma" in low:
                continue                     # 结构查询不算取数
            # 仅计数（count(*) 且不取 total/payload）不涉及「取哪一代」——
            # 门禁里 `before/after = count(*)` 用来验「有没有写库」，与代无关。
            if re.search(r"count\s*\(", low) and not re.search(r"\b(total|payload)\b", low):
                ok.append({"file": _rel(fp), "line": i + 1, "code": line.strip()[:110],
                           "allow": "仅计数，不取金额"})
                n += 1
                continue
            n += 1
            ctx = "\n".join(lines[max(0, i - 6): min(len(lines), i + 7)])
            hit = next(((pat, why) for pat, why in ALLOW_PATTERNS
                        if re.search(pat, ctx, re.I)), None)
            rec = {"file": _rel(fp), "line": i + 1, "code": line.strip()[:110],
                   "allow": hit[1] if hit else None}
            if not hit and has_log_filter and re.search(r"order\s+by\s+(id|rowid)", ctx, re.I):
                rec["allow"] = "按日志区间过滤（Python 侧 last_log_id is not null）"
                hit = ("(pyside)", rec["allow"])
            if not hit and not _is_product(rec["file"]):
                rec["allow"] = "审计/证明脚本，全表遍历是用途"
                hit = ("(audit)", rec["allow"])
            (ok if hit else bad).append(rec)
    return ok, bad, n


def check():
    ok, bad, n = scan()
    if n == 0:
        return {"status": "UNVER", "detail": "未发现任何 fee_result 取数语句（扫描范围可能不对）",
                "cmd": "python tools\\qa\\fee_result_reader_gate.py", "obs": {}}
    if bad:
        return {"status": "FAIL",
                "detail": "%d/%d 处 fee_result 取数未按代取数：%s"
                          % (len(bad), n,
                             "；".join("%s:%s" % (b["file"], b["line"]) for b in bad[:4])),
                "cmd": "python tools\\qa\\fee_result_reader_gate.py",
                "obs": {"bad": bad, "ok": ok}}
    return {"status": "PASS",
            "detail": "%d 处 fee_result 取数全部按代取数（%s）"
                      % (n, "、".join(sorted({o["allow"] for o in ok}))),
            "cmd": "python tools\\qa\\fee_result_reader_gate.py",
            "obs": {"ok": ok, "bad": []}}


def main(argv=None):
    ap = argparse.ArgumentParser(description="fee_result 取数写法判据")
    ap.add_argument("--json", default=None)
    a = ap.parse_args(argv)
    r = check()
    print("FEE_RESULT_READER=%s  %s" % (r["status"], r["detail"]))
    for o in (r["obs"].get("ok") or []):
        print("   OK  %-46s:%-4s %s" % (o["file"], o["line"], o["allow"]))
    for b in (r["obs"].get("bad") or []):
        print("   !!  %-46s:%-4s %s" % (b["file"], b["line"], b["code"]))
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
