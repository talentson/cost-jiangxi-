# -*- coding: utf-8 -*-
"""看多档价页（默认 2021-01 p9）的块：找出含「/」的价格格与档位标签，判断列结构。"""
import importlib.util, sys
sys.stdout.reconfigure(encoding="utf-8")
P = r"D:\dsh\计价软件\tools\info_price\parse_info_price_ocr.py"
spec = importlib.util.spec_from_file_location("pip_ocr", P); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
issue = sys.argv[1] if len(sys.argv) > 1 else "2021-01"
pno = int(sys.argv[2]) if len(sys.argv) > 2 else 9
base = r"D:\dsh\计价软件\out\信息价\ocr2021_blocks\江西省材料价格参考信息%s年第%d期.ocr.jsonl" % (issue[:4], int(issue[5:7]))
up = r"D:\dsh\计价软件\out\信息价\ocr2021_blocks\upright_%s.jsonl" % issue.replace("-", "")
per = m.load_blocks(base)
bl = m.load_blocks(up).get(pno) or per[pno]
print("p%d blocks=%d upright=%s" % (pno, len(bl), pno in m.load_blocks(up)))
sl = [b for b in bl if "/" in b["text"]]
print("含 / 的块 %d：" % len(sl))
for b in sorted(sl, key=lambda b: (b["y0"], b["x0"]))[:14]:
    print("   y=%5.0f-%5.0f x=%5.0f-%5.0f %r" % (b["y0"], b["y1"], b["x0"], b["x1"], b["text"]))
# 取一行的全部块
if sl:
    hit = sl[0]
    print("\n同行块：")
    for b in sorted([x for x in bl if abs(m.yc(x) - m.yc(hit)) < 22], key=lambda x: x["x0"]):
        print("   x=%5.0f %r" % (b["x0"], b["text"]))
