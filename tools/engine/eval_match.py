# -*- coding: utf-8 -*-
"""评估清单→定额匹配基线：对 bill_quota_map 全量计算 Top1/Top3 命中率并写 CSV。

只读 sjms_quota.sqlite（mode=ro）。输出为命中率统计，不作为审定件。
"""
from __future__ import annotations

import csv
import os
import sqlite3
import sys
from decimal import Decimal

# 保证直接 python tools/engine/eval_match.py 也能导入 tools.*
HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(os.path.dirname(HERE))
if WS not in sys.path:
    sys.path.insert(0, WS)

from tools.engine.quota_match import suggest
from tools.model.project import BillItem

DB_PATH = os.path.join(WS, "out", "sjms_quota.sqlite")
OUT_CSV = os.path.join(WS, "out", "quota_match_eval.csv")
OUT_RATES = os.path.join(WS, "out", "quota_match_eval_rates.csv")


def _load_map() -> list[sqlite3.Row]:
    if not os.path.exists(DB_PATH):
        raise SystemExit("缺少定额库: %s" % DB_PATH)
    uri = "file:%s?mode=ro" % DB_PATH.replace("\\", "/")
    con = sqlite3.connect(uri, uri=True)
    con.row_factory = sqlite3.Row
    try:
        rows = con.execute(
            'SELECT "记录号", "项目编码", "项目名称", "定额编号", "定额名称"'
            " FROM bill_quota_map ORDER BY \"记录号\""
        ).fetchall()
    finally:
        con.close()
    return list(rows)


def _bill_from_row(row: sqlite3.Row) -> BillItem:
    return BillItem(
        code=row["项目编码"] or "",
        name=row["项目名称"] or "",
        feature="",
        unit="",
        qty=Decimal("0"),
        price=Decimal("0"),
        amount=Decimal("0"),
    )


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except OSError:
            pass
    rows = _load_map()
    if not rows:
        raise SystemExit("bill_quota_map 为空")
    detail = []
    top1_hits = 0
    top3_hits = 0
    for row in rows:
        bill = _bill_from_row(row)
        suggestions = suggest(bill, k=5)
        nos = [no for no, _conf in suggestions]
        truth = row["定额编号"] or ""
        hit1 = bool(nos) and nos[0] == truth
        hit3 = truth in nos[:3]
        if hit1:
            top1_hits += 1
        if hit3:
            top3_hits += 1
        sug_text = " | ".join(
            "%s:%.4f" % (no, conf) for no, conf in suggestions
        )
        detail.append(
            {
                "记录号": row["记录号"],
                "项目编码": row["项目编码"],
                "项目名称": row["项目名称"],
                "真实定额编号": truth,
                "真实定额名称": row["定额名称"],
                "top1": nos[0] if nos else "",
                "top3": " | ".join(nos[:3]),
                "hit_top1": int(hit1),
                "hit_top3": int(hit3),
                "suggestions": sug_text,
            }
        )
    n = len(rows)
    top1_rate = top1_hits / n
    top3_rate = top3_hits / n

    os.makedirs(os.path.dirname(OUT_CSV), exist_ok=True)
    with open(OUT_CSV, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "记录号",
                "项目编码",
                "项目名称",
                "真实定额编号",
                "真实定额名称",
                "top1",
                "top3",
                "hit_top1",
                "hit_top3",
                "suggestions",
            ],
        )
        writer.writeheader()
        writer.writerows(detail)
    with open(OUT_RATES, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["metric", "hits", "n", "rate"])
        writer.writeheader()
        writer.writerow({"metric": "Top1", "hits": top1_hits, "n": n, "rate": "%.4f" % top1_rate})
        writer.writerow({"metric": "Top3", "hits": top3_hits, "n": n, "rate": "%.4f" % top3_rate})

    print("n=%d" % n)
    print("Top1=%d/%d=%.4f" % (top1_hits, n, top1_rate))
    print("Top3=%d/%d=%.4f" % (top3_hits, n, top3_rate))
    print("CSV=" + OUT_CSV)
    print("RATES=" + OUT_RATES)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
