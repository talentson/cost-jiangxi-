# -*- coding: utf-8 -*-
"""标定探针：用页内「单位」表头词与价格串词，检验 OCR y 与矢量线 y 的比例是否随页不同。
思路：对同一页，OCR 词 y 与「同名文本在文本层/线条位置」应线性对应；这里用
图片高度/词最大 y 得到该页实际比例，比较 S=2.56 的偏差。"""
import json, sys
from collections import defaultdict
sys.stdout.reconfigure(encoding="utf-8")
J = r"D:\dsh\计价软件\out\信息价\ocr2021_06_repair\江西省材料价格参考信息2021年第6期.ocr.jsonl"
raw = defaultdict(list)
with open(J, encoding="utf-8") as fh:
    for line in fh:
        d = json.loads(line)
        raw[d["page"]].append(d)
for p in (58, 104, 123, 54, 51):
    ws = raw.get(p, [])
    if not ws:
        print("p%s 无词" % p); continue
    mx = max(w["x1"] for w in ws); my = max(w["y1"] for w in ws)
    print("p%-4s 词%4d｜max x %6.0f max y %6.0f｜若 595/842pt：x比 %.3f y比 %.3f"
          % (p, len(ws), mx, my, mx / 595.0, my / 842.0))
