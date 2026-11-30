# -*- coding: utf-8 -*-
"""扫描件控制价 PDF 的 OCR 结构化：渲染页 → RapidOCR（带坐标）→ 行重组 → 表格/关键行提取。"""
from __future__ import annotations

import io
import json
import os
import re
import sys

sys.path.insert(0, r"D:/dsh/计价软件/_pylibs2")
sys.stdout.reconfigure(encoding="utf-8")

import numpy as np
import pymupdf
from PIL import Image
from rapidocr_onnxruntime import RapidOCR

ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out"))
OUT = os.path.join(ROOT, "造价资料采集-江西", "03_解析")
KEYS = ("招标控制价", "分部分项工程量清单计价合计", "定额人工费", "定额机械费",
        "安全文明施工措施费", "规费", "税金", "合计")


def rows_from(res, tol: int = 12):
    items = []
    for box, txt, score in (res or []):
        xs = [p[0] for p in box]
        ys = [p[1] for p in box]
        items.append((sum(ys) / 4, min(xs), txt.strip()))
    items.sort()
    rows, cur, last_y = [], [], None
    for y, x, t in items:
        if last_y is not None and abs(y - last_y) > tol:
            rows.append(sorted(cur, key=lambda p: p[0]))
            cur = []
        cur.append((x, t))
        last_y = y
    if cur:
        rows.append(sorted(cur, key=lambda p: p[0]))
    return rows


def main(path: str) -> int:
    eng = RapidOCR()
    doc = pymupdf.open(path)
    all_rows, pages = [], []
    for pno in range(doc.page_count):
        pix = doc[pno].get_pixmap(dpi=200)
        im = np.array(Image.open(io.BytesIO(pix.tobytes("png"))))
        res, _ = eng(im)
        rows = rows_from(res)
        pages.append({"page": pno + 1, "rows": [[t for _x, t in r] for r in rows]})
        all_rows.extend(rows)
        print("  p%-2d %d 行" % (pno + 1, len(rows)), flush=True)
    doc.close()

    flat = [" ".join(t for _x, t in r) for r in all_rows]
    hits = [ln for ln in flat if any(k in ln for k in KEYS)]
    total = None
    for ln in flat:
        m = re.search(r"招标控制价[\s\S]{0,30}?([\d,]+\.?\d*)", ln)
        if m:
            total = float(m.group(1).replace(",", ""))
            break
    os.makedirs(OUT, exist_ok=True)
    base = os.path.splitext(os.path.basename(path))[0]
    with open(os.path.join(OUT, base + "_OCR.json"), "w", encoding="utf-8") as fh:
        json.dump({"file": base, "pages": pages, "total": total}, fh, ensure_ascii=False, indent=1)
    # 汇总表结构化：编号 + 名称 + 金额
    summary = []
    for ln in flat:
        m = re.match(r"^\s*([一二三四五六七八九十\d\.]+)\s+(\S.{0,24}?)\s+([\d,]+\.\d{2})\s*$", ln)
        if m:
            summary.append({"序号": m.group(1), "项目": m.group(2),
                            "金额": float(m.group(3).replace(",", ""))})
    with open(os.path.join(OUT, base + "_汇总表.csv"), "w", encoding="utf-8-sig") as fh:
        fh.write("序号,项目,金额\n")
        for r in summary:
            fh.write("%s,%s,%s\n" % (r["序号"], r["项目"], r["金额"]))
    print("控制价 %s；关键行 %d 条；汇总项 %d 条；落盘 %s_OCR.json / _汇总表.csv"
          % (total, len(hits), len(summary), base))
    for ln in hits[:8]:
        print("   ·", ln[:80])
    return 0


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        ROOT, "造价资料采集-江西", "01_原始", "景德镇市·乐平市", "2025", "控制价",
        "乐平洪岩镇湖村大坑河床清理工程_控制价.pdf")
    raise SystemExit(main(target))
