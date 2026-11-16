# -*- coding: utf-8 -*-
"""fee_result 口径判据（只读）：当前有效行（最后一行）的 total 必须与源表工程总造价同口径。

背景（2026-11-16，数据侧报、引擎核实后的准确形态）：
  合盛路 fee_result 有 10 行，其中 id 1–7 **没有 `下浮` 键**（下浮逻辑上线前写的，total 是下浮前），
  id 8–10 有 `下浮` 键且 total = 9,699,371.21 = 源表。所以不是「fee_result 不带下浮」，
  而是**同一张表里混着两代记录**——谁取到哪一行决定结论。
  `cmd_report` / `export-xml` 取 `order by id desc limit 1`（最后一行）= 新代，正确；
  但任何按 id、按时间范围或「相邻两行」取数的下游，都可能取到旧代。

判定（每库一档）：
  OK_APPLIED     最后一行 total == 源表 且带 `下浮` 键
  OK_PLAIN       最后一行 total == 源表（该工程本就不下浮）
  STALE_ROWS     最后一行 total == 源表 ÷ 0.945（或差 = 源表×(1/0.945−1)）→ 有效行仍是下浮前（缺陷）
  MISMATCH       最后一行 total 与源表既不等也不成 0.945 关系（缺陷）
  NA             无源表总造价 / 无 fee_result（如实记，不判）

用法：python tools\\real\\check_fee_result_caliber.py   退出码 0 全 OK/NA，1 有 STALE_ROWS/MISMATCH
"""
import glob
import json
import os
import sqlite3
import sys
from decimal import Decimal as D

WS = r"D:\dsh\计价软件"
REAL = os.path.join(WS, "out", "projects", "real")
K = D("0.945")
Q = D("0.01")


def _d(x):
    if x is None:
        return None
    s = str(x).strip().replace(",", "")
    return None if s in ("", "None", "null") else D(s)


def check(db):
    con = sqlite3.connect("file:%s?mode=ro" % db.replace("\\", "/"), uri=True)
    con.row_factory = sqlite3.Row
    tabs = {r[0] for r in con.execute("select name from sqlite_master where type='table'")}
    name = os.path.basename(os.path.dirname(db))
    if "fee_result" not in tabs:
        con.close()
        return {"name": name, "verdict": "NA", "why": "无 fee_result"}
    ps = None
    if "project_summary" in tabs:
        for r in con.execute("select label,amount from project_summary"):
            if "工程总造价" in str(r["label"] or ""):
                ps = _d(r["amount"])
    rows = con.execute("select id,total,payload from fee_result order by id").fetchall()
    con.close()
    if not rows:
        return {"name": name, "verdict": "NA", "why": "fee_result 空"}
    last = rows[-1]
    try:
        p = json.loads(last["payload"] or "{}")
    except Exception:
        p = {}
    has_disc = ("下浮" in p) or (p.get("下浮率") not in (None, ""))
    stale = 0
    for r in rows:
        try:
            rp = json.loads(r["payload"] or "{}")
        except Exception:
            rp = {}
        if not (("下浮" in rp) or (rp.get("下浮率") not in (None, ""))):
            stale += 1
    t = _d(last["total"])
    if ps is None or t is None:
        return {"name": name, "verdict": "NA",
                "why": "源表总造价=%s 有效行 total=%s 历史代行=%d" % (ps, t, stale)}
    if t == ps:
        return {"name": name, "verdict": "OK_APPLIED" if has_disc else "OK_PLAIN",
                "why": "有效行 id=%s total=%s 历史代行=%d" % (last["id"], t, stale)}
    if (t * K).quantize(Q) == ps:
        return {"name": name, "verdict": "STALE_ROWS",
                "why": "有效行 id=%s total=%s = 源表÷0.945（下浮前）｜历史代行=%d"
                       % (last["id"], t, stale)}
    return {"name": name, "verdict": "MISMATCH",
            "why": "有效行 id=%s total=%s ≠ 源表 %s（差 %s）｜历史代行=%d"
                   % (last["id"], t, ps, t - ps, stale)}


def main():
    dbs = sorted(glob.glob(os.path.join(REAL, "*", "project.db")))
    print("=" * 100)
    print("fee_result 口径判据：%d 个真实工程库" % len(dbs))
    res = [check(d) for d in dbs]
    for r in res:
        print("  %-26s %-12s %s" % (r["name"], r["verdict"], r["why"]))
    bad = [r for r in res if r["verdict"] in ("STALE_ROWS", "MISMATCH")]
    from collections import Counter
    print("-" * 100)
    print("分布：%s" % dict(Counter(r["verdict"] for r in res)))
    print("FEE_RESULT_CALIBER=%s 缺陷=%d" % ("PASS" if not bad else "FAIL", len(bad)))
    for r in bad:
        print("  !! %s ｜ %s ｜ %s" % (r["name"], r["verdict"], r["why"]))
    print("=" * 100)
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
