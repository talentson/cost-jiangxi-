# -*- coding: utf-8 -*-
"""诊断竖向分市页：打印列映射与前 3 条解析结果。
用法：python diag_cols.py <期> <页>"""
import importlib.util, sys, json
sys.stdout.reconfigure(encoding="utf-8")
P = r"D:\dsh\计价软件\tools\info_price\parse_info_price_ocr.py"
spec = importlib.util.spec_from_file_location("pip_ocr", P)
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)

FILES = {1: r"D:\dsh\计价软件\out\信息价\ocr2021_blocks\江西省材料价格参考信息2021年第1期.ocr.jsonl",
         6: r"D:\dsh\计价软件\out\信息价\ocr2021_blocks\江西省材料价格参考信息2021年第6期.ocr.jsonl"}
issue, pno = int(sys.argv[1]), int(sys.argv[2])
per_page = m.load_blocks(FILES[issue])
rot, isrot = m.rotate_blocks(per_page[pno])
print("rotated=%s" % isrot)
cols, hy = m.build_columns(rot)
print("hy=%s" % hy)
for k, v in sorted(cols.items(), key=lambda kv: kv[1][0]):
    print("  %-8s x=%6.0f-%6.0f c=%6.0f" % (k, v[0], v[1], v[2]))
rows = []
m.parse_page_columns(rot, "2021-%02d" % issue, pno, "x.pdf", rows, {"section": ""})
print("\nrows=%d" % len(rows))
for r in rows[:6]:
    print("  ", json.dumps(r, ensure_ascii=False))
