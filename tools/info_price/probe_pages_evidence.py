# -*- coding: utf-8 -*-
"""取证：给定页打印「页标题 + 目标行原文块」，并打印含运费口径的整段（p88）。"""
import importlib.util, sys
sys.stdout.reconfigure(encoding="utf-8")
P = r"D:\dsh\计价软件\tools\info_price\parse_info_price_ocr.py"
spec = importlib.util.spec_from_file_location("pip_ocr", P); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
J = r"D:\dsh\计价软件\out\信息价\ocr2021_blocks\江西省材料价格参考信息2021年第6期.ocr.jsonl"
UP = r"D:\dsh\计价软件\out\信息价\ocr2021_blocks\upright_202106.jsonl"
per = m.load_blocks(J)
up = m.load_blocks(UP)


def blocks(p):
    return up.get(p) or per[p]


for p in (85, 117, 138, 62, 104, 72, 88):
    bl = blocks(p)
    title = max(bl, key=lambda b: len(b["text"]))["text"][:60]
    print("\n=== p%d 标题：%s" % (p, title))
    for b in sorted(bl, key=lambda b: b["y0"]):
        if "生石灰" in b["text"] or "中(粗)砂" in b["text"].replace("（", "("):
            row = sorted([x for x in bl if abs(m.yc(x) - m.yc(b)) < 22], key=lambda x: x["x0"])
            print("  行:", " | ".join(x["text"].strip() for x in row)[:150])

print("\n=== p88 运费口径整段 ===")
bl = up.get(88) or per[88]
for b in sorted(bl, key=lambda b: (b["y0"], b["x0"])):
    t = b["text"].strip()
    if any(k in t for k in ("运费", "公里", "价格含", "自定", "说明", "包含")):
        print("  y=%.0f x=%.0f %s" % (b["y0"], b["x0"], t))
