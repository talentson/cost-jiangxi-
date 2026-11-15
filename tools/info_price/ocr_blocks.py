# -*- coding: utf-8 -*-
"""RapidOCR 带坐标识别：输出 .ocr.jsonl（每块一行：page/x0/y0/x1/y1/text/score）。

与 D:\\dsh\\审计业务组\\执行底稿\\scripts\\ocr_rapid.py 的区别：
  后者只输出按行重建的纯文本（丢坐标），无法做「表头列边界 / 序号列锚行」解析；
  本脚本保留每块的像素坐标（默认 200dpi 像素空间），供 parse_info_price_ocr.py 复用
  parse_info_price.py 的列分组逻辑。

用法：
  <py> ocr_blocks.py <pdf...> --out-dir DIR [--dpi 200] [--pages 1-20] [--skip-existing]
输出：<base>.ocr.jsonl + _ocr_blocks_stats.json
"""
import argparse
import json
import os
import sys
import time

OCR_LIB = r"D:\dsh\_py_ocr"
TMP_ROOT = r"D:\dsh\_tmp_ocr"
if os.path.isdir(OCR_LIB) and OCR_LIB not in sys.path:
    sys.path.insert(0, OCR_LIB)

try:
    import pymupdf as fitz
except ImportError:  # noqa: BLE001
    import fitz  # type: ignore


def build_engine():
    try:
        from rapidocr import RapidOCR
    except ImportError:
        from rapidocr_onnxruntime import RapidOCR
    return RapidOCR()


def parse_pages(spec, total):
    if not spec:
        return list(range(1, total + 1))
    out = []
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            out.extend(range(int(a), int(b) + 1))
        else:
            out.append(int(part))
    return [p for p in out if 1 <= p <= total]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--dpi", type=int, default=200)
    ap.add_argument("--pages", default="")
    ap.add_argument("--skip-existing", action="store_true")
    args = ap.parse_args()
    os.makedirs(args.out_dir, exist_ok=True)
    os.makedirs(TMP_ROOT, exist_ok=True)

    t0 = time.time()
    engine = build_engine()
    print(f"[ENGINE] RapidOCR 就绪 {time.time() - t0:.1f}s", flush=True)

    stats = []
    for src in args.paths:
        base = os.path.splitext(os.path.basename(src))[0]
        out_file = os.path.join(args.out_dir, base + ".ocr.jsonl")
        if args.skip_existing and os.path.exists(out_file):
            print(f"[SKIP] {base}", flush=True)
            continue
        t1 = time.time()
        nblocks = 0
        scores = []
        try:
            doc = fitz.open(src)
            pages = parse_pages(args.pages, len(doc))
            tmp = os.path.join(TMP_ROOT, f"ob_{os.getpid()}.png")
            with open(out_file, "w", encoding="utf-8", buffering=1) as fh:
                for i in pages:
                    page = doc[i - 1]
                    page.get_pixmap(dpi=args.dpi).save(tmp)
                    result, _ = engine(tmp)
                    for item in result or []:
                        box, text, score = item[0], item[1], float(item[2])
                        xs = [p[0] for p in box]
                        ys = [p[1] for p in box]
                        fh.write(json.dumps({
                            "page": i,
                            "x0": round(min(xs), 2), "y0": round(min(ys), 2),
                            "x1": round(max(xs), 2), "y1": round(max(ys), 2),
                            "text": text, "score": round(score, 4),
                        }, ensure_ascii=False) + "\n")
                        nblocks += 1
                        scores.append(score)
                    if i % 5 == 0:
                        print(f"  {base} p{i}/{len(pages)} blocks={nblocks} {time.time() - t1:.0f}s", flush=True)
            doc.close()
            rec = {"src": src, "out": out_file, "ok": True, "pages": len(pages),
                   "blocks": nblocks, "avg_score": round(sum(scores) / len(scores), 4) if scores else 0.0,
                   "seconds": round(time.time() - t1, 1)}
        except Exception as exc:  # noqa: BLE001
            rec = {"src": src, "out": out_file, "ok": False,
                   "error": f"{type(exc).__name__}: {exc}", "seconds": round(time.time() - t1, 1)}
        stats.append(rec)
        flag = "[OK]  " if rec.get("ok") else "[FAIL]"
        print(f"{flag} {base} | pages {rec.get('pages', 0)} | blocks {rec.get('blocks', 0)} | "
              f"置信 {rec.get('avg_score', '-')} | {rec['seconds']}s", flush=True)

    sp = os.path.join(args.out_dir, "_ocr_blocks_stats.json")
    old = []
    if os.path.exists(sp):
        try:
            old = json.load(open(sp, encoding="utf-8"))
        except Exception:  # noqa: BLE001
            old = []
    merged = {r["out"]: r for r in old if isinstance(r, dict) and r.get("out")}
    for r in stats:
        merged[r["out"]] = r
    with open(sp, "w", encoding="utf-8") as fh:
        json.dump(list(merged.values()), fh, ensure_ascii=False, indent=2)
    print("统计:", sp, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
