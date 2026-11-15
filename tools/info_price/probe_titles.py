# -*- coding: utf-8 -*-
"""探：471 个候选页的 OCR 词流里是否有页标题（含『新增』/城市名），特别是 p122。"""
import json, os, sys
from collections import defaultdict, Counter
sys.stdout.reconfigure(encoding="utf-8")
BLK = r"D:\dsh\计价软件\out\信息价\ocr2021_blocks"
REPAIR = r"D:\dsh\计价软件\out\信息价\ocr2021_06_repair"
S = 2155.0 / 842.0

def blocks(issue):
    ym = issue.replace("-", "")[:6]
    out = defaultdict(list)
    p1 = os.path.join(BLK, "upright_%s.jsonl" % ym)
    if os.path.exists(p1):
        for line in open(p1, encoding="utf-8"):
            d = json.loads(line)
            out[d["page"]].append(dict(x0=d["x0"]/S, x1=d["x1"]/S, y0=d["y0"]/S, y1=d["y1"]/S, t=d["text"]))
    if os.path.isdir(REPAIR):
        for f in os.listdir(REPAIR):
            if f.endswith(".ocr.jsonl") and ym[2:6] in f:
                for line in open(os.path.join(REPAIR, f), encoding="utf-8"):
                    d = json.loads(line)
                    out[d["page"]].append(dict(x0=d["x0"]/S, x1=d["x1"]/S, y0=d["y0"]/S, y1=d["y1"]/S, t=d["text"]))
    return out

for iss, pg in [("2021-06", 122), ("2021-06", 76), ("2021-06", 123), ("2021-04", 28), ("2021-05", 104)]:
    ws = blocks(iss).get(pg) or []
    print("=" * 70)
    print("%s p%d 词 %d 个；y 最小 12 个词（按 y0）:" % (iss, pg, len(ws)))
    for w in sorted(ws, key=lambda w: w["y0"])[:12]:
        print("   y0=%6.1f x0=%6.1f  %r" % (w["y0"], w["x0"], w["t"]))
    hits = [w["t"] for w in ws if ("新增" in w["t"]) or ("市" in w["t"]) or ("县" in w["t"]) or ("区" in w["t"])]
    print("   含 市/县/区/新增 的词：%s" % hits[:12])
