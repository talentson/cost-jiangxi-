# -*- coding: utf-8 -*-
"""同名跨册但基价不一致的清单：这些不是「多来源重复」，而是同名不同子目。"""
from __future__ import annotations

import collections
import os
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out"))
DB = os.path.join(ROOT, "sjms_quota.sqlite")
OUT = os.path.join(ROOT, "造价资料采集-江西", "00_清单", "同名异价清单.xlsx")


def main(tol: float = 0.01, limit: int = 300) -> int:
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    rows = con.execute("SELECT 子目编号, 册, 子目名称, 子目单位, 基价 FROM quota_consum_full").fetchall()
    con.close()
    by = collections.defaultdict(lambda: collections.defaultdict(list))
    for code, book, name, unit, base in rows:
        by[(code, name)][book].append((base or 0, unit or ""))
    out = []
    for (code, name), books in by.items():
        if len(books) < 2:
            continue
        vals = [max(b for b, _u in v) for v in books.values()]
        lo, hi = min(vals), max(vals)
        if hi - lo <= tol * max(hi, 1):
            continue
        out.append({"编号": code, "名称": name, "册数": len(books),
                    "最低基价": round(lo, 2), "最高基价": round(hi, 2),
                    "倍数": round(hi / lo, 2) if lo else None,
                    "册与价": "；".join("%s %.2f（%s）"
                                       % (b.split("/")[-1].strip()[:16], max(x for x, _ in v),
                                          v[0][1] or "-") for b, v in list(books.items())[:4])})
    out.sort(key=lambda x: -(x["倍数"] or 0))
    total = len(out)
    out = out[:limit]
    from openpyxl import Workbook
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    from tools.engine.cost_collect import _sheet
    wb = Workbook()
    wb.remove(wb.active)
    _sheet(wb, "同名异价", out, ["编号", "名称", "册数", "最低基价", "最高基价", "倍数", "册与价"])
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    wb.save(OUT)
    print("同名异价 %d 个（导出 %d）→ %s" % (total, len(out), OUT))
    for x in out[:5]:
        print("   %-10s %-20s %s 倍  %.2f ~ %.2f"
              % (x["编号"], str(x["名称"])[:18], x["倍数"], x["最低基价"], x["最高基价"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
