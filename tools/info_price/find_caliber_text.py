# -*- coding: utf-8 -*-
"""在 2021-06 的 OCR 块里检索计量口径原句（到场价/运费/松方/压实/含税等），给出页码+原文。"""
import importlib.util, os, sys
sys.stdout.reconfigure(encoding="utf-8")
P = r"D:\dsh\计价软件\tools\info_price\parse_info_price_ocr.py"
spec = importlib.util.spec_from_file_location("pip_ocr", P); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
J = r"D:\dsh\计价软件\out\信息价\ocr2021_blocks\江西省材料价格参考信息2021年第6期.ocr.jsonl"
per = m.load_blocks(J)
KW = ["到场", "运费", "松方", "压实", "含税", "不含税", "信息参考价", "计量", "说明", "价格组成", "交货", "出厂"]
hits = []
for pno, bl in per.items():
    for b in bl:
        t = b["text"].strip()
        if any(k in t for k in KW) and len(t) >= 6:
            hits.append((pno, t))
hits.sort()
print("命中 %d 条（页, 原文）" % len(hits))
for pno, t in hits[:40]:
    print("  p%-4s %s" % (pno, t[:100]))
