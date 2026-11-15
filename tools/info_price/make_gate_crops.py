# -*- coding: utf-8 -*-
"""闸门③ 回原件：把抽样行的源页裁成竖条，拼成一张对照图，供逐字核对。
用法：python make_gate_crops.py <issue> <sample20.csv> [--out DIR]
产物：<out>/crops.png（20 行条带，每行上方标「页|材料名|规格|城市|价格」）
"""
import argparse, csv, importlib.util, json, os, sys
sys.stdout.reconfigure(encoding="utf-8")
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0, r"D:\dsh\_py_ocr")
try:
    import pymupdf as fitz
except ImportError:  # noqa: BLE001
    import fitz

P = r"D:\dsh\计价软件\tools\info_price\parse_info_price_ocr.py"
spec = importlib.util.spec_from_file_location("pip_ocr", P)
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)

BASE = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息"
BLOCKS = r"D:\dsh\计价软件\out\信息价\ocr2021_blocks"
WS = r"D:\dsh\计价软件"


def find_pdf(issue):
    month = int(issue.split("-")[1])
    d = next(os.path.join(BASE, n) for n in os.listdir(BASE)
             if n.startswith(issue[:4]) and ("第%d期" % month) in n)
    return os.path.join(d, next(f for f in os.listdir(d) if f.lower().endswith(".pdf")))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("issue"); ap.add_argument("sample")
    ap.add_argument("--out", default="")
    ap.add_argument("--dpi", type=int, default=200)
    a = ap.parse_args()
    out = a.out or os.path.join(WS, "out", "信息价", "_gate", a.issue)
    os.makedirs(out, exist_ok=True)
    rows = list(csv.DictReader(open(a.sample, encoding="utf-8-sig")))
    base_jsonl = os.path.join(BLOCKS, "江西省材料价格参考信息%s年第%d期.ocr.jsonl"
                              % (a.issue[:4], int(a.issue[5:7])))
    per = m.load_blocks(base_jsonl)
    up_jsonl = os.path.join(BLOCKS, "upright_%s.jsonl" % a.issue.replace("-", ""))
    up = m.load_blocks(up_jsonl) if os.path.exists(up_jsonl) else {}
    doc = fitz.open(find_pdf(a.issue))
    strips = []
    meta = []
    for r in rows:
        pno = int(r["页码"])
        blocks = up.get(pno) or per[pno]
        upright = bool(up.get(pno))
        name = (r["材料名称"] or "")[:6]
        hit = None
        for b in blocks:
            if name and name in b["text"]:
                hit = b
                break
        if hit is None:
            continue
        page = doc[pno - 1]
        pix = page.get_pixmap(dpi=a.dpi)
        img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        if upright:
            img = img.rotate(-90, expand=True)
        y0 = max(0, int(hit["y0"]) - 26); y1 = min(img.height, int(hit["y1"]) + 26)
        strip = img.crop((0, y0, img.width, y1))
        # 统一宽度
        w = 1600
        strip = strip.resize((w, max(20, int(strip.height * w / strip.width))), Image.LANCZOS)
        canvas = Image.new("RGB", (w, strip.height + 26), "white")
        canvas.paste(strip, (0, 26))
        d = ImageDraw.Draw(canvas)
        d.text((6, 6), "p%d | %s | %s | %s | %s" % (pno, r["材料名称"], r["规格型号"], r["城市"], r["价格"]),
               fill="black")
        strips.append(canvas)
        meta.append(dict(page=pno, name=r["材料名称"], spec=r["规格型号"], city=r["城市"], price=r["价格"]))
    if not strips:
        print("NO_STRIPS"); return 3
    H = sum(s.height + 6 for s in strips)
    W = max(s.width for s in strips)
    mont = Image.new("RGB", (W, H), "white")
    y = 0
    for s in strips:
        mont.paste(s, (0, y)); y += s.height + 6
    p = os.path.join(out, "crops.png")
    mont.save(p)
    json.dump(meta, open(os.path.join(out, "crops.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("crops=%d -> %s (%dx%d)" % (len(strips), p, mont.width, mont.height))
    return 0


if __name__ == "__main__":
    sys.exit(main())
