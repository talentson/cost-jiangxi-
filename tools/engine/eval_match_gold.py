# -*- coding: utf-8 -*-
"""通用金样本评测（按清单聚合，名称取自 13 清单标准库）。

用法：python tools/engine/eval_match_gold.py --table bill_quota_map_nas [--limit N]
判据：Top1/Top3 = 命中该清单任一真实定额（只评测真实定额在本库存在的清单）。
"""
from __future__ import annotations

import argparse
import csv
import os
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(os.path.dirname(HERE))
if WS not in sys.path:
    sys.path.insert(0, WS)

from tools.engine.quota_match import suggest  # noqa: E402
from tools.model.project import BillItem  # noqa: E402

DB = os.path.join(WS, "out", "sjms_quota.sqlite")


def load_std13_names(con) -> dict[str, str]:
    names = {}
    for code, name in con.execute('SELECT "项目编码", "项目名称" FROM std13_bill'):
        key = "".join(ch for ch in str(code or "") if ch.isdigit())[:9]
        if key and key not in names:
            names[key] = str(name or "")
    return names


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--table", default="bill_quota_map")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    cols = [r[1] for r in con.execute(f'PRAGMA table_info("{args.table}")')]
    code_col = next(c for c in cols if c in ("清单编码", "项目编码"))
    name_col = "项目名称" if "项目名称" in cols else None
    rows = con.execute(
        f'SELECT "{code_col}", "{name_col or code_col}", "定额编号" FROM "{args.table}"'
    ).fetchall()
    std13 = load_std13_names(con)
    in_db = {r[0] for r in con.execute("SELECT DISTINCT 编号 FROM quota")}
    con.close()

    gold: dict[str, dict] = {}
    for code, raw_name, quota in rows:
        if quota not in in_db:
            continue
        digits = "".join(ch for ch in str(code) if ch.isdigit())
        name = std13.get(digits[:9]) or ""
        if not name:
            candidate = str(raw_name or "")
            # 跳过「分部分项｜工程名」这类行标签
            name = "" if ("｜" in candidate or candidate == str(code)) else candidate
        rec = gold.setdefault(str(code), {"name": name, "quotas": set()})
        rec["quotas"].add(quota)
    items = [(c, r) for c, r in gold.items() if r["name"]]
    if args.limit:
        items = items[: args.limit]

    top1 = top3 = 0
    fails = []
    for code, rec in items:
        bill = BillItem(code=code, name=rec["name"], feature="", unit="",
                        qty=0, price=0, amount=0)  # type: ignore[arg-type]
        sug = [no for no, _ in suggest(bill, k=3)]
        if sug[:1] and sug[0] in rec["quotas"]:
            top1 += 1
        if any(no in rec["quotas"] for no in sug[:3]):
            top3 += 1
        else:
            fails.append([code, rec["name"], "|".join(sorted(rec["quotas"])), "|".join(sug)])
    n = len(items) or 1
    print(f"table={args.table} 清单数={len(items)}（有名且在库内）"
          f" Top1={top1}/{len(items)}={top1/n:.4f} Top3={top3}/{len(items)}={top3/n:.4f}")
    out = os.path.join(WS, "out", f"match_fail_{args.table}.csv")
    with open(out, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["清单编码", "清单名称", "真实定额(任一)", "Top3"])
        w.writerows(fails)
    print("失败样本 ->", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
