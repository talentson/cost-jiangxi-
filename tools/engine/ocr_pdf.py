# -*- coding: utf-8 -*-
"""PDF（无文本层）→ 逐页 PNG → RapidOCR → 合并 txt。

用法：python ocr_pdf.py <pdf> <out_dir> [--pages 1-5] [--dpi 220]
只读 PDF；产物：<out_dir>/page_XXXX.png、<out_dir>/<pdf名>.ocr.txt、_meta.json
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, r"D:\dsh\计价软件\_pylibs2")
sys.stdout.reconfigure(encoding="utf-8")
import fitz  # noqa: E402
from rapidocr_onnxruntime import RapidOCR  # noqa: E402


def parse_pages(spec: str, total: int):
    if not spec:
        return list(range(total))
    out = []
    for part in spec.split(","):
        if "-" in part:
            a, b = part.split("-")
            out.extend(range(int(a) - 1, min(int(b), total)))
        else:
            out.append(int(part) - 1)
    return [i for i in out if 0 <= i < total]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf")
    ap.add_argument("out_dir")
    ap.add_argument("--pages", default="")
    ap.add_argument("--dpi", type=int, default=220)
    a = ap.parse_args()

    os.makedirs(a.out_dir, exist_ok=True)
    ocr = RapidOCR()
    doc = fitz.open(a.pdf)
    idx = parse_pages(a.pages, doc.page_count)
    texts = []
    t0 = time.time()
    for n in idx:
        page = doc[n]
        pix = page.get_pixmap(dpi=a.dpi)
        png = os.path.join(a.out_dir, "page_%04d.png" % (n + 1))
        pix.save(png)
        res, _ = ocr(png)
        txt = "\n".join(x[1] for x in (res or []))
        texts.append((n + 1, txt))
        print("page %d/%d chars=%d" % (n + 1, doc.page_count, len(txt)), flush=True)
    out_txt = os.path.join(a.out_dir, os.path.splitext(os.path.basename(a.pdf))[0] + ".ocr.txt")
    with open(out_txt, "w", encoding="utf-8") as f:
        for n, t in texts:
            f.write("\n\n===== page %d =====\n%s" % (n, t))
    meta = {"pdf": a.pdf, "pages": len(idx), "dpi": a.dpi,
            "seconds": round(time.time() - t0, 1), "txt": out_txt}
    with open(os.path.join(a.out_dir, "_meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    print("DONE", meta)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
