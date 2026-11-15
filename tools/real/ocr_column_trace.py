# -*- coding: utf-8 -*-
"""OCR 块列位溯源：某页某个串格文本，原本落在哪一列（单位/规格/价格/名称）。

用处：`UNIT_MAP_ERR` 那类「强度等级/型号串进单位列」的行，判它是不是列错位，需要的证据是
**列头位置**，不是 PDF 原件。OCR 块自带 x0/x1/y0，直接比 x 区间就能判：
  · 找出该页表头行（y0 最小的一批块里含「单位 / 规格 / 材料名称 / 信息参考价」的）；
  · 取出要查的文本块 x 区间；
  · 与各列表头 x 区间求重叠，给出最可能归属的列。

用法：
  python tools\\real\\ocr_column_trace.py --page 123 --text 萍乡
  python tools\\real\\ocr_column_trace.py --page 139 --text m² --near m3
"""
import argparse
import io
import json
import os
import sys

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OCR = os.path.join(WS, "out", "信息价", "ocr2021_blocks",
                   "江西省材料价格参考信息2021年第6期.ocr.jsonl")
HEADER_WORDS = ("单位", "规格", "材料名称", "信息参考价", "序号", "备注", "增值税", "单价")


def load_page(pg):
    out = []
    with io.open(OCR, encoding="utf-8") as fh:
        for line in fh:
            try:
                d = json.loads(line)
            except Exception:
                continue
            if int(float(str(d.get("page")).strip())) == pg:
                out.append(d)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--page", type=int, required=True)
    ap.add_argument("--text", required=True, help="要溯源的文本（子串匹配）")
    ap.add_argument("--near", default="", help="可选：同时打印包含该词的块，便于对照")
    a = ap.parse_args()

    blocks = load_page(a.page)
    if not blocks:
        print("该页无 OCR 块：p%d" % a.page)
        return 2

    # 表头行：y0 落在页面顶部区域内、且含表头词的块
    top = min(float(b["y0"]) for b in blocks)
    heads = [b for b in blocks
             if float(b["y0"]) - top < 120
             and any(w in str(b.get("text") or "") for w in HEADER_WORDS)]
    heads.sort(key=lambda b: float(b["x0"]))
    print("== p%d 表头块（y0 距页顶 <120，按 x 排）==" % a.page)
    for b in heads:
        print("  x %7.1f–%7.1f  y=%6.1f  %r"
              % (float(b["x0"]), float(b["x1"]), float(b["y0"]), str(b["text"])[:24]))

    hits = [b for b in blocks if a.text in str(b.get("text") or "")]
    print("\n== 命中「%s」的块 %d 个 ==" % (a.text, len(hits)))
    for b in hits[:12]:
        x0, x1 = float(b["x0"]), float(b["x1"])
        # 归属列：与该块 x 区间重叠最多的表头
        best, best_ov = None, 0.0
        for h in heads:
            ov = min(x1, float(h["x1"])) - max(x0, float(h["x0"]))
            if ov > best_ov:
                best, best_ov = h, ov
        who = (str(best.get("text")) if best else "（无对应表头）")
        print("  x %7.1f–%7.1f  y=%6.1f  %r  → 列头=%-8s 重叠=%.0f"
              % (x0, x1, float(b["y0"]), str(b["text"])[:24], who[:10], best_ov))

    if a.near:
        near = [b for b in blocks if a.near in str(b.get("text") or "")]
        print("\n== 对照「%s」%d 个 ==" % (a.near, len(near)))
        for b in near[:8]:
            print("  x %7.1f–%7.1f  y=%6.1f  %r"
                  % (float(b["x0"]), float(b["x1"]), float(b["y0"]), str(b["text"])[:24]))
    print("\nOCR_COLUMN_TRACE=DONE p%d 命中=%d" % (a.page, len(hits)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
