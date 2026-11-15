# -*- coding: utf-8 -*-
"""带坐标的 OCR 输出（RapidOCR → JSONL 块：page/x0/y0/x1/y1/text/score）。

用途：把扫描版 PDF 识别成「文本 + bbox」块流，供按列还原表格（如国标附录清单项目表的
项目编码/名称/单位/规则六列）。与 ocr_rapid.py 的区别只是保留坐标。

用法：
    set PYTHONUTF8=1
    <venv python> ocr_boxes.py <pdf...> --out-dir DIR [--dpi 200] [--pages 1-20]

输出：<out>/<pdf 名>.blocks.jsonl  每行一个块：
    {"page":1,"x0":..,"y0":..,"x1":..,"y1":..,"text":"...","score":0.99}
"""
import argparse
import json
import os
import sys
import time

OCR_LIB = r"D:\dsh\_py_ocr"
TMP_ROOT = r"D:\dsh\_tmp"
if os.path.isdir(OCR_LIB) and OCR_LIB not in sys.path:
    sys.path.insert(0, OCR_LIB)

import pymupdf as fitz  # noqa: E402


def build_engine():
    try:
        from rapidocr import RapidOCR
    except ImportError:
        from rapidocr_onnxruntime import RapidOCR
    return RapidOCR()


def ocr_blocks(engine, path):
    result, _elapse = engine(path)
    blocks = []
    for item in result or []:
        box, text, score = item[0], item[1], float(item[2])
        xs = [p[0] for p in box]
        ys = [p[1] for p in box]
        blocks.append({
            "x0": round(min(xs), 1), "y0": round(min(ys), 1),
            "x1": round(max(xs), 1), "y1": round(max(ys), 1),
            "text": text, "score": round(score, 4),
        })
    return blocks


def parse_pages(spec, total):
    if not spec:
        return list(range(1, total + 1))
    out = []
    for part in spec.split(","):
        part = part.strip()
        if "-" in part:
            a, b = part.split("-", 1)
            out.extend(range(int(a), int(b) + 1))
        elif part:
            out.append(int(part))
    return [p for p in out if 1 <= p <= total]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pdfs", nargs="+")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--dpi", type=int, default=200)
    ap.add_argument("--pages", default="")
    args = ap.parse_args()
    os.makedirs(args.out_dir, exist_ok=True)
    os.makedirs(TMP_ROOT, exist_ok=True)

    engine = build_engine()
    for src in args.pdfs:
        base = os.path.splitext(os.path.basename(src))[0]
        out = os.path.join(args.out_dir, base + ".blocks.jsonl")
        doc = fitz.open(src)
        pages = parse_pages(args.pages, len(doc))
        t0 = time.time()
        n_blocks = 0
        with open(out, "w", encoding="utf-8") as fh:
            for i in pages:
                page = doc[i - 1]
                img = os.path.join(TMP_ROOT, f"ob_{os.getpid()}_{i}.png")
                page.get_pixmap(dpi=args.dpi).save(img)
                blocks = ocr_blocks(engine, img)
                for b in blocks:
                    b["page"] = i
                    fh.write(json.dumps(b, ensure_ascii=False) + "\n")
                n_blocks += len(blocks)
                try:
                    os.remove(img)
                except OSError:
                    pass
        doc.close()
        print(f"[OK] {base} | pages {len(pages)} | blocks {n_blocks} | {time.time()-t0:.1f}s -> {out}")


if __name__ == "__main__":
    main()
