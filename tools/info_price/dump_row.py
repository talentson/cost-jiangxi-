# -*- coding: utf-8 -*-
"""打印某页某关键词附近的全部块（行内），看单位字符是否被并进相邻块。"""
import importlib.util, sys
sys.stdout.reconfigure(encoding="utf-8")
P = r"D:\dsh\计价软件\tools\info_price\parse_info_price_ocr.py"
spec = importlib.util.spec_from_file_location("pip_ocr", P); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
j = r"D:\dsh\计价软件\out\信息价\ocr2021_blocks\江西省材料价格参考信息2021年第6期.ocr.jsonl"
per = m.load_blocks(j)
pno = int(sys.argv[1]); kw = sys.argv[2]
bl = per[pno]
hit = next(b for b in bl if kw in b["text"])
print("hit y=%s-%s x=%s-%s %r" % (hit["y0"], hit["y1"], hit["x0"], hit["x1"], hit["text"]))
for b in sorted([b for b in bl if abs(m.yc(b) - m.yc(hit)) < 26], key=lambda b: b["x0"]):
    print("  x=%6.0f-%6.0f %r" % (b["x0"], b["x1"], b["text"]))
