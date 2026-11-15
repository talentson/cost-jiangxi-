# -*- coding: utf-8 -*-
"""调试旋转页：是否识别为旋转、旋转后行聚类与前几行解析结果。"""
import importlib.util
import sys

sys.stdout.reconfigure(encoding="utf-8")
P = r"D:\dsh\计价软件\tools\info_price\parse_info_price_ocr.py"
spec = importlib.util.spec_from_file_location("pip_ocr", P)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

JSONL = r"D:\dsh\计价软件\out\信息价\ocr2021_blocks\江西省材料价格参考信息2021年第1期.ocr.jsonl"
per_page = mod.load_blocks(JSONL)
for pno in [int(x) for x in sys.argv[1:]]:
    blocks = per_page[pno]
    tall = sum(1 for b in blocks if (b["y1"] - b["y0"]) > 1.6 * max(1.0, b["x1"] - b["x0"]))
    rot, flag = mod.rotate_blocks(blocks)
    print(f"p{pno} blocks={len(blocks)} tall={tall} ratio={tall/len(blocks):.2f} rotated={flag}")
    hy1 = mod.header_bottom(rot)
    print("   header_bottom", hy1)
    body = [b for b in rot if hy1 is None or mod.yc(b) > hy1 + 2]
    cl = mod.cluster_rows(body)
    print("   clusters", len(cl))
    for c in cl[:4]:
        rec = mod.row_of(c)
        txt = " | ".join(f"{b['text'][:14]}@{b['x0']:.0f}" for b in c)
        print("    rec=", rec)
        print("     ", txt[:180])
