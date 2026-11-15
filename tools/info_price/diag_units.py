# -*- coding: utf-8 -*-
"""看某页 OCR 块里的拉丁字母块（单位 t/m3 等）以及「单位」列附近有什么。
用法：python diag_units.py <期> <页>"""
import importlib.util, sys
sys.stdout.reconfigure(encoding="utf-8")
P = r"D:\dsh\计价软件\tools\info_price\parse_info_price_ocr.py"
spec = importlib.util.spec_from_file_location("pip_ocr", P)
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
FILES = {1: r"D:\dsh\计价软件\out\信息价\ocr2021_blocks\江西省材料价格参考信息2021年第1期.ocr.jsonl",
         6: r"D:\dsh\计价软件\out\信息价\ocr2021_blocks\江西省材料价格参考信息2021年第6期.ocr.jsonl"}
issue, pno = int(sys.argv[1]), int(sys.argv[2])
bl = m.load_blocks(FILES[issue])[pno]
lat = [b for b in bl if any(c.isascii() and c.isalpha() for c in b["text"])]
print("块 %d，含拉丁字母块 %d" % (len(bl), len(lat)))
for b in lat[:25]:
    print("  y=%6.0f-%6.0f x=%6.0f-%6.0f %r" % (b["y0"], b["y1"], b["x0"], b["x1"], b["text"]))
rot, isrot = m.rotate_blocks(bl)
cols, hy = m.build_columns(rot)
if cols:
    u = cols.get("单位")
    print("\n单位列 span=%s" % (u,))
    if u:
        band = [b for b in rot if u[0] - 10 <= m.xc(b) <= u[1] + 10]
        print("落进单位列的块 %d 个：" % len(band))
        for b in band[:10]:
            print("  y=%6.0f x=%6.0f %r" % (b["y0"], b["x0"], b["text"]))
