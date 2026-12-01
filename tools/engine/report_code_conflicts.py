# -*- coding: utf-8 -*-
"""导出跨册重号清单：同编号在不同册里是不同子目的 Top 名单，供人工确认优先册。"""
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
OUT = os.path.join(ROOT, "造价资料采集-江西", "00_清单", "定额跨册重号清单.xlsx")


def main(limit: int = 500) -> int:
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    rows = con.execute("SELECT 编号, 册, 名称, 单位, 来源 FROM quota_index_merged").fetchall()
    con.close()
    by = collections.defaultdict(list)
    for code, book, name, unit, src in rows:
        by[code].append({"册": book, "名称": name, "单位": unit, "来源": src})
    conflict = []
    for code, items in by.items():
        names = {i["名称"] for i in items}
        if len(names) <= 1:
            continue
        conflict.append({"编号": code, "名称种数": len(names), "册数": len(items),
                         "册与名称": "；".join("%s → %s" % (i["册"].split("/")[-1].strip()[:18],
                                                          str(i["名称"])[:22])
                                            for i in items[:6])})
    conflict.sort(key=lambda x: (-x["名称种数"], -x["册数"]))
    total = len(conflict)
    conflict = conflict[:limit]
    from openpyxl import Workbook
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    from tools.engine.cost_collect import _sheet
    wb = Workbook()
    wb.remove(wb.active)
    _sheet(wb, "跨册重号", conflict, ["编号", "名称种数", "册数", "册与名称"])
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    wb.save(OUT)
    print("跨册重号 %d 个（导出前 %d）→ %s" % (total, len(conflict), OUT))
    for c in conflict[:5]:
        print("   %-8s %2d 种｜%s" % (c["编号"], c["名称种数"], c["册与名称"][:70]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
