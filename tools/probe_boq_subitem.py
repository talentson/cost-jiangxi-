# -*- coding: utf-8 -*-
"""查 580 项里唯一那 1 条 boq_subitem 是什么、从哪来；再确认 sheet 清单。"""
import os
import glob
import sqlite3

ROOT = r"D:\dsh\计价软件"
PROJ = os.path.join(ROOT, "out", "projects", "real")

print("== 全 13 本 boq_subitem 计数")
tot = 0
for db in sorted(glob.glob(os.path.join(PROJ, "白改黑-*", "project.db"))):
    con = sqlite3.connect(db)
    c = con.cursor()
    tabs = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")]
    if "boq_subitem" not in tabs:
        print("   %-16s 无 boq_subitem" % os.path.basename(os.path.dirname(db)))
        con.close(); continue
    n = c.execute("SELECT COUNT(*) FROM boq_subitem").fetchone()[0]
    nb = c.execute("SELECT COUNT(*) FROM boq_item").fetchone()[0]
    tot += n
    print("   %-16s 清单 %-3d / 子目 %d" % (os.path.basename(os.path.dirname(db)), nb, n))
    if n:
        cols = [r[1] for r in c.execute("PRAGMA table_info(boq_subitem)")]
        print("      boq_subitem 列:", cols)
        for r in c.execute("SELECT * FROM boq_subitem LIMIT 5"):
            print("      ", dict(zip(cols, r)))
    con.close()
print("合计子目:", tot)

print("")
print("== 两套工作簿的 sheet 清单（抽查 2 本）")
for p in (os.path.join(ROOT, "samples", "白改黑", "高新区航空小镇基础设施一期工程（结算审核）",
                       "白改黑道路及梧桐大道附属", "合盛路", "合盛路.xlsx"),
          os.path.join(ROOT, "samples", "白改黑",
                       "1、高新区航空小镇基础设施一期工程设计采购施工总承包工程（白改黑道路及梧桐大道附属）工程（审核书）",
                       "高新区航空小镇基础设施一期工程设计采购施工总承包工程（白改黑道路及梧桐大道附属）工程",
                       "合盛路", "合盛路.xlsx")):
    from openpyxl import load_workbook
    wb = load_workbook(p, data_only=True, read_only=True)
    print("   %-10s %s" % (os.path.basename(os.path.dirname(p)), wb.sheetnames))
    wb.close()
