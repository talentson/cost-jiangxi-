# -*- coding: utf-8 -*-
"""按工程清单批量出「组价方案表」xlsx：每条清单列出历史套法、子目、含量、直接费。

只读 project.db 与参考库；产物落 <项目>/out/组价方案_<日期>.xlsx。
"""
from __future__ import annotations

import datetime
import os
import sqlite3
import sys

sys.path.insert(0, r"D:\dsh\计价软件")
sys.path.insert(0, r"D:\dsh\计价软件\_pylibs2")
sys.stdout.reconfigure(encoding="utf-8")
import openpyxl  # noqa: E402
from tools.engine.bill_similar import similar_bills  # noqa: E402
from tools.engine.plan_price import plans_for  # noqa: E402


def build(project_dir: str) -> tuple[str, dict]:
    db = os.path.join(project_dir, "project.db")
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    rows = con.execute("SELECT code, name, unit, qty FROM boq_item ORDER BY id").fetchall()
    con.close()

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "组价方案"
    ws.append(["清单编码", "清单名称", "单位", "工程量", "方案序", "方案来源",
               "定额子目", "子目名称", "含量", "折算含量", "定额基价", "小计", "方案直接费", "基价来源", "可计价",
               "区间下限", "区间上限", "置信度"])
    have = multi = 0
    for r in rows:
        plans = plans_for(r["code"])
        if plans:
            have += 1
        if len(plans) >= 2:
            multi += 1
        if not plans:
            refs = similar_bills(r["code"], r["name"] or "", "", k=1)
            ref = ("相似清单：" + refs[0].code + " " + refs[0].name[:16] + "（" + refs[0].source[:20] + "）"
                   ) if refs else "无任何参考"
            ws.append([r["code"], r["name"], r["unit"], float(r["qty"] or 0), "", ref,
                       "", "", "", "", "", ""])
            continue
        costs = [float(x.cost) for x in plans]
        lo, hi = min(costs), max(costs)
        for i, p in enumerate(plans, 1):
            for j, row in enumerate(p.rows):
                ws.append([r["code"], r["name"], r["unit"], float(r["qty"] or 0),
                           i if j == 0 else "", p.source if j == 0 else "",
                           row.quota, row.name, float(row.content), float(row.base),
                           float(row.norm), float(row.cost), float(p.cost) if j == 0 else "",
                           lo if j == 0 else "", hi if j == 0 else "",
                           p.confidence if j == 0 else "",
                           (row.source or "")[:40],
                           "是" if float(row.base) > 0 else "否"])
    out_dir = os.path.join(project_dir, "out")
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, "组价方案_%s.xlsx" % datetime.date.today().strftime("%Y%m%d"))
    wb.save(out)
    stats = {"bills": len(rows), "have": have, "multi": multi,
             "rate": round(have / len(rows), 4) if rows else 0}
    return out, stats


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: plan_report.py <项目目录>")
        raise SystemExit(2)
    path, st = build(sys.argv[1])
    print("清单 %d 条｜有套法 %d（%.1f%%）｜≥2 套法 %d"
          % (st["bills"], st["have"], st["rate"] * 100, st["multi"]))
    print("XLSX=" + path)
