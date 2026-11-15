# -*- coding: utf-8 -*-
"""打印指定页的全部块（紧凑），用于诊断版式。"""
import importlib.util
import sys

sys.stdout.reconfigure(encoding="utf-8")
P = r"D:\dsh\计价软件\tools\info_price\parse_info_price_ocr.py"
spec = importlib.util.spec_from_file_location("pip_ocr", P)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

JSONL = r"D:\dsh\计价软件\out\信息价\ocr2021_blocks\江西省材料价格参考信息2021年第1期.ocr.jsonl"
per_page = mod.load_blocks(JSONL)
pno = int(sys.argv[1])
n = int(sys.argv[2]) if len(sys.argv) > 2 else 60
blocks = sorted(per_page[pno], key=lambda b: ((b["y0"] + b["y1"]) / 2, b["x0"]))
print(f"===== p{pno} blocks={len(blocks)} =====")
for b in blocks[:n]:
    print(f"y={b['y0']:6.0f}-{b['y1']:6.0f} x={b['x0']:6.0f}-{b['x1']:6.0f} {b['text'][:50]}")
