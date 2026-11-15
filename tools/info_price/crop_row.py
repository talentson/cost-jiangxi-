# -*- coding: utf-8 -*-
"""裁一条行带看源表：给定期/页/关键词，输出该行 200dpi 条带 PNG。
用法：python crop_row.py <2021-06> <页> <关键词> [up]"""
import importlib.util, os, sys
sys.stdout.reconfigure(encoding="utf-8")
from PIL import Image
sys.path.insert(0, r"D:\dsh\_py_ocr")
try:
    import pymupdf as fitz
except ImportError:  # noqa: BLE001
    import fitz
P = r"D:\dsh\计价软件\tools\info_price\parse_info_price_ocr.py"
spec = importlib.util.spec_from_file_location("pip_ocr", P); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
BASE = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息"
BL = r"D:\dsh\计价软件\out\信息价\ocr2021_blocks"
issue, pno, kw = sys.argv[1], int(sys.argv[2]), sys.argv[3]
up = len(sys.argv) > 4 and sys.argv[4] == "up"
j = os.path.join(BL, "江西省材料价格参考信息%s年第%d期.ocr.jsonl" % (issue[:4], int(issue[5:7])))
per = m.load_blocks(j)
blocks = per[pno]
if up:
    uj = os.path.join(BL, "upright_%s.jsonl" % issue.replace("-", ""))
    blocks = m.load_blocks(uj).get(pno, blocks)
month = int(issue.split("-")[1])
d = next(os.path.join(BASE, n) for n in os.listdir(BASE) if n.startswith(issue[:4]) and ("第%d期" % month) in n)
pdf = os.path.join(d, next(f for f in os.listdir(d) if f.lower().endswith(".pdf")))
doc = fitz.open(pdf); page = doc[pno - 1]
pix = page.get_pixmap(dpi=200)
img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
if up:
    img = img.rotate(-90, expand=True)
hit = next((b for b in blocks if kw in b["text"]), None)
if not hit:
    print("NO_HIT", kw); raise SystemExit(3)
y0, y1 = max(0, int(hit["y0"]) - 40), min(img.height, int(hit["y1"]) + 40)
crop = img.crop((0, y0, img.width, y1))
out = r"D:\dsh\计价软件\out\信息价\_gate\crop_%s_p%d.png" % (issue, pno)
os.makedirs(os.path.dirname(out), exist_ok=True)
crop.save(out)
print("saved", out, crop.size, "hit=", hit["text"][:30])
