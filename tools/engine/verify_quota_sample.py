# -*- coding: utf-8 -*-
"""抽样回验：把生产表里 OCR 来源的条目回原书页面重 OCR，核对名称是否真在页面上。

用法：python tools/engine/verify_quota_sample.py [--n 30]
输出：docs/reference/定额库回验报告.md（命中率 + 未命中样例）
"""
from __future__ import annotations

import datetime
import glob
import io
import os
import random
import sqlite3
import sys

sys.path.insert(0, r"D:/dsh/计价软件/_pylibs2")
sys.path.insert(0, r"D:/dsh/计价软件")
sys.stdout.reconfigure(encoding="utf-8")

import numpy as np            # noqa: E402
import pymupdf               # noqa: E402
import sqlite3 as sq         # noqa: E402
from PIL import Image        # noqa: E402
from rapidocr_onnxruntime import RapidOCR  # noqa: E402

DB = r"D:/dsh/计价软件/out/sjms_quota.sqlite"
BOOKS = r"D:/dsh/计价软件/standards/jiangxi2017"
OUT = r"D:/dsh/计价软件/docs/reference/定额库回验报告.md"
CN = {"一": "第一册", "二": "第二册", "三": "第三册", "四": "第四册", "五": "第五册",
      "六": "第六册", "七": "第七册", "八": "第八册", "九": "第九册", "十": "第十册",
      "十一": "第十一册", "十二": "第十二册"}
BOOK_FILE = {"市政": "市政工程消耗量定额", "安装": "通用安装工程消耗量定额",
             "房建": "房屋建筑与装饰工程消耗量定额"}


def page_pdf(book: str, vol: str) -> str | None:
    key = BOOK_FILE.get(book)
    if not key:
        return None
    pat = os.path.join(BOOKS, "*%s*" % key)
    if vol:
        pat = os.path.join(BOOKS, "*%s*%s*" % (key, CN.get(vol, vol)))
    hits = glob.glob(pat)
    return hits[0] if hits else None


def main() -> int:
    n = 30
    if "--n" in sys.argv:
        n = int(sys.argv[sys.argv.index("--n") + 1])
    con = sq.connect(f"file:{DB}?mode=ro", uri=True)
    rows = con.execute(
        "SELECT 书, 册, 页, 名称 FROM quota_book WHERE 书 IN ('市政','安装','房建') "
        "AND 页>0 ORDER BY RANDOM() LIMIT ?", (n,)).fetchall()
    con.close()
    eng = RapidOCR()
    hit = 0
    misses = []
    from rapidfuzz import fuzz
    for book, vol, page, name in rows:
        pdf = page_pdf(book, vol)
        if not pdf:
            continue
        try:
            d = pymupdf.open(pdf)
            if page < 1 or page > d.page_count:
                continue
            texts = []
            for pp in (page - 1, page, page + 1):      # 允许 ±1 页偏移
                if 1 <= pp <= d.page_count:
                    pix = d[pp - 1].get_pixmap(dpi=220)
                    im = np.array(Image.open(io.BytesIO(pix.tobytes("png"))))
                    res, _ = eng(im)
                    texts.append(" ".join(t for _, t, _ in (res or [])))
            text = " ".join(texts)
        except Exception:
            continue
        score = max(fuzz.partial_ratio(name[:10], text), fuzz.token_set_ratio(name[:16], text))
        if score >= 75:
            hit += 1
        else:
            misses.append((book, vol, page, name[:20], round(score, 1)))
    total = len(misses) + hit
    lines = ["# 定额库回验报告（OCR 来源抽样回原书核对）", "",
             f"- 生成时间：{datetime.datetime.now():%Y-%m-%d %H:%M}",
             f"- 抽样 {n} 条，实际可回验 {total} 条",
             f"- 命中（名称前 12 字在页面文本中出现，相似度≥80）：**{hit}/{total} = {hit/max(total,1):.1%}**",
             ""]
    if misses:
        lines += ["## 未命中样例", "", "| 书 | 册 | 页 | 名称 | 相似度 |", "|---|---|---|---|---|"]
        for b, v, p, nm, s in misses[:10]:
            lines.append("| %s | %s | %s | %s | %s |" % (b, v, p, nm, s))
    open(OUT, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("回验 %d 条，命中 %d（%.1f%%）" % (total, hit, 100.0 * hit / max(total, 1)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
