# -*- coding: utf-8 -*-
"""检查「转正后 OCR」的块：单位 t 是否识别、城市表头是否成串、价格与城市列是否对得上。
用法：python check_upright.py <upright.jsonl> [页]"""
import json, sys
from collections import defaultdict
sys.stdout.reconfigure(encoding="utf-8")
per = defaultdict(list)
for line in open(sys.argv[1], encoding="utf-8"):
    b = json.loads(line)
    per[b["page"]].append(b)
pno = int(sys.argv[2]) if len(sys.argv) > 2 else sorted(per)[0]
bl = per[pno]
print("p%d blocks=%d  img Ymax=%.0f Xmax=%.0f" % (pno, len(bl), max(b["y1"] for b in bl), max(b["x1"] for b in bl)))
lat = [b for b in bl if b["text"].strip() in ("t", "m3", "m2", "kg", "m", "个", "套")]
print("单位类块 %d：%s" % (len(lat), [(b["text"], round(b["x0"]), round(b["y0"])) for b in lat[:8]]))
hdr = [b for b in bl if ("材料名称" in b["text"] or "序号" in b["text"] or "税率" in b["text"]
                         or b["text"].strip().endswith("市") or b["text"].strip() in
                         ("南昌", "九江", "上饶", "抚州", "宜春", "吉安", "赣州", "景德镇", "萍乡", "新余", "鹰潭"))]
print("表头类块 %d：" % len(hdr))
for b in sorted(hdr, key=lambda b: b["x0"]):
    print("   x=%5.0f-%5.0f y=%5.0f %r" % (b["x0"], b["x1"], b["y0"], b["text"]))
print("\n前 3 行（y 递增）:")
for b in sorted(bl, key=lambda b: (b["y0"], b["x0"]))[:30]:
    print("   y=%5.0f x=%5.0f-%5.0f %r" % (b["y0"], b["x0"], b["x1"], b["text"]))
