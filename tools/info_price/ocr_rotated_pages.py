# -*- coding: utf-8 -*-
"""把竖排（90°旋转）页**转正后再 OCR**，解决竖排 `t`/城市表头被读成 `1` 或漏识别的问题。

输出：每块 page/upright=1/x0/y0/x1/y1/text/score（坐标为转正后 200dpi 图像空间）。
用法：python ocr_rotated_pages.py <2021-06> <59,60,84> --out <file.ocr.jsonl> [--dpi 200]
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, r"D:\dsh\_py_ocr")
try:
    import pymupdf as fitz
except ImportError:  # noqa: BLE001
    import fitz
from PIL import Image

BASE = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息"
TMP = r"D:\dsh\计价软件\_tmp"


def find_pdf(issue):
    month = int(issue.split("-")[1])
    d = next(os.path.join(BASE, n) for n in os.listdir(BASE)
             if n.startswith(issue[:4]) and ("第%d期" % month) in n)
    return os.path.join(d, next(f for f in os.listdir(d) if f.lower().endswith(".pdf")))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("issue")
    ap.add_argument("pages")
    ap.add_argument("--out", required=True)
    ap.add_argument("--dpi", type=int, default=200)
    ap.add_argument("--rotate", type=int, default=-90, help="PIL 旋转角度，-90=顺时针")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    from rapidocr_onnxruntime import RapidOCR
    engine = RapidOCR()
    os.makedirs(TMP, exist_ok=True)
    pdf = find_pdf(args.issue)
    doc = fitz.open(pdf)
    pages = []
    for part in args.pages.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            pages.extend(range(int(a), int(b) + 1))
        else:
            pages.append(int(part))
    png = os.path.join(TMP, "rot_%s.png" % args.issue)
    n_all = 0
    t0 = time.time()
    with open(args.out, "w", encoding="utf-8", buffering=1) as fh:
        for pno in pages:
            page = doc[pno - 1]
            page.get_pixmap(dpi=args.dpi).save(png)
            img = Image.open(png).rotate(args.rotate, expand=True)
            img.save(png)
            res, _ = engine(png)
            n = 0
            for item in res or []:
                box, text, score = item[0], item[1], float(item[2])
                xs = [p[0] for p in box]
                ys = [p[1] for p in box]
                fh.write(json.dumps({"page": pno, "upright": 1,
                                     "x0": round(min(xs), 2), "y0": round(min(ys), 2),
                                     "x1": round(max(xs), 2), "y1": round(max(ys), 2),
                                     "text": text, "score": round(score, 4)}, ensure_ascii=False) + "\n")
                n += 1
            n_all += n
            print("p%-4d blocks=%-4d %s" % (pno, n, "%.0fs" % (time.time() - t0)), flush=True)
    print("[TOTAL] pages=%d blocks=%d -> %s" % (len(pages), n_all, args.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
