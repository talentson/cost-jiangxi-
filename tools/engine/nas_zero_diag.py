# -*- coding: utf-8 -*-
"""0 配对件的版面诊断：看表-09 前几行，判断为何抽不出（只读）。"""
import csv, os, sys, openpyxl
sys.stdout.reconfigure(encoding="utf-8")
INV = r"D:\dsh\计价软件\out\nas_table09_gold_inventory.csv"
WORK = r"D:\dsh\计价软件\_tmp\lo_hits"

inv = [r for r in csv.DictReader(open(INV, encoding="utf-8-sig")) if int(r["配对条数"]) == 0 and not r["备注"]]


def open_book(r):
    p = r["绝对路径"]
    if p.lower().endswith((".xlsx", ".xlsm")):
        return p
    cands = [f for f in os.listdir(WORK) if f.endswith(".xlsx")
             and os.path.splitext(os.path.basename(p))[0] in f]
    return os.path.join(WORK, cands[0]) if cands else ""


for r in inv[:8]:
    q = open_book(r)
    if not q:
        print("%-40s 无转换件" % os.path.basename(r["绝对路径"])); continue
    wb = openpyxl.load_workbook(q, read_only=True, data_only=True)
    t = [s for s in wb.sheetnames if "表-09" in s or "综合单价分析" in s]
    print("\n== %s ｜ sheets=%d ｜ 表09=%s" % (os.path.basename(r["绝对路径"]), len(wb.sheetnames), t[:3]))
    for name in t[:1]:
        ws = wb[name]
        rows = []
        for i, row in enumerate(ws.iter_rows(values_only=True)):
            if i > 12:
                break
            cells = [str(c)[:14] for c in row[:6] if c is not None]
            if cells:
                rows.append(cells)
        print("   工作表 %r 前几行：" % name)
        for x in rows[:8]:
            print("     ", x)
    wb.close()
