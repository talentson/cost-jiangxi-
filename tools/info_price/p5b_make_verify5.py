# -*- coding: utf-8 -*-
"""把 P5-b p123 的 5 行裁图拼成一张带标签的对照图（标签取线格 CSV 的行内容）。"""
import csv, os, sys
sys.stdout.reconfigure(encoding="utf-8")
from PIL import Image, ImageDraw, ImageFont
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
DIR = os.path.join(GATE, "_p5b")
raw = list(csv.reader(open(os.path.join(GATE, "P5-b_p123_grid_raw.csv"), encoding="utf-8-sig")))
hdr, body = raw[0], raw[1:]
picks = [b for b in body if b[8].strip()][:5]
try:
    font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 16)
except Exception:
    font = ImageFont.load_default()
imgs = []
for i, b in enumerate(picks, 1):
    p = os.path.join(DIR, "row_%02d.png" % i)
    if not os.path.exists(p):
        continue
    im = Image.open(p).convert("RGB")
    lab = "行%s：序号=%s 名称=%s 规格=%s 单位=%s 价=%s/%s/%s/%s" % (
        b[0], b[4], b[5][:10], b[6][:16], b[8], b[9], b[10], b[11], b[12])
    imgs.append((lab, im))
W = max(im.width for _, im in imgs) if imgs else 1200
sheet = Image.new("RGB", (W, sum(20 + im.height + 4 for _, im in imgs)), "white")
d = ImageDraw.Draw(sheet); y = 0
for lab, im in imgs:
    d.text((4, y), lab, fill="black", font=font); y += 20
    sheet.paste(im, (0, y)); y += im.height + 4
out = os.path.join(DIR, "verify5.png")
sheet.save(out)
print("->", out, sheet.size, "共 %d 行" % len(imgs))
