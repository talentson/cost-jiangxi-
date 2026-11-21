# -*- coding: utf-8 -*-
"""解析台班费用定额（机械/仪表）PDF：定额编号 + 机械名称 + 规格 → 名称（单位=台班）。

版式（实测 2017 机械台班）：
    定额编号行：990304004 990304008 …（9 位数字，横向排列）
    其下 ~40px：机械名称（如「汽车式起重机」，跨列）
    再下 ~80px：参数名（如「提升质量(t)」）
    再下 ~120px：每列参数值（如 8、10）
→ 名称 = 「机械名称 参数值+参数单位」

用法：python tools/engine/parse_timeshift.py --book 机械台班
"""
from __future__ import annotations

import argparse
import glob
import io
import os
import re
import sqlite3
import sys

sys.path.insert(0, r"D:/dsh/计价软件/_pylibs2")
sys.path.insert(0, r"D:/dsh/计价软件")
sys.stdout.reconfigure(encoding="utf-8")

import numpy as np            # noqa: E402
import pymupdf               # noqa: E402
from PIL import Image        # noqa: E402
from rapidocr_onnxruntime import RapidOCR  # noqa: E402

BOOKS = r"D:/dsh/计价软件/standards/jiangxi2017"
DB = r"D:/dsh/计价软件/out/sjms_quota.sqlite"
CODE9 = re.compile(r"^\d{9}$")
CJK = re.compile(r"[\u4e00-\u9fff]{2,}")


def page_items(eng, page):
    pix = page.get_pixmap(dpi=200)
    im = np.array(Image.open(io.BytesIO(pix.tobytes("png"))))
    res, _ = eng(im)
    out = []
    for box, txt, score in (res or []):
        cx = sum(p[0] for p in box) / 4.0
        cy = sum(p[1] for p in box) / 4.0
        out.append((txt.strip(), cx, cy))
    return out


def parse_page(items) -> list[tuple[str, str, str]]:
    codes = [(t, cx, cy) for t, cx, cy in items if CODE9.match(t)]
    if not codes:
        return []
    rows = []
    for code, cx, cy in codes:
        below = sorted((i for i in items if cy < i[2] < cy + 260), key=lambda i: i[2])
        # 机械名称：cy+20..cy+70 内、含中文、x 最接近 code 的
        mach = [i for i in below if i[2] < cy + 70 and CJK.search(i[0])]
        name = min(mach, key=lambda i: abs(i[1] - cx))[0] if mach else ""
        # 参数名：cy+70..cy+110
        param = [i for i in below if cy + 70 <= i[2] < cy + 115 and CJK.search(i[0])]
        pname = min(param, key=lambda i: abs(i[1] - cx))[0] if param else ""
        # 参数值：cy+110..cy+150，同列
        val = [i for i in below if cy + 110 <= i[2] < cy + 160 and abs(i[1] - cx) < 60]
        pval = val[0][0] if val else ""
        spec = re.sub(r"[（(].*?[)）]", "", pname or "")
        full = (name + " " + (spec + pval if pval else "")).strip()
        if name:
            rows.append((code, full, "台班"))
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--book", default="机械台班")
    a = ap.parse_args()
    pat = {"机械台班": "*施工机械台班*", "仪表台班": "*仪器仪表台班*"}[a.book]
    files = glob.glob(os.path.join(BOOKS, pat))
    if not files:
        print("未找到 PDF")
        return 2
    eng = RapidOCR()
    con = sqlite3.connect(DB)
    con.execute("DELETE FROM quota_book_ocr WHERE 书=?", (a.book,))
    total = 0
    for f in files:
        d = pymupdf.open(f)
        rows = []
        for pno in range(d.page_count):
            try:
                for code, name, unit in parse_page(page_items(eng, d[pno])):
                    rows.append((a.book, "", pno + 1, code, name, unit))
            except Exception as exc:
                print("页 %d 失败 %s" % (pno + 1, exc))
        con.executemany("INSERT INTO quota_book_ocr(书,册,页,编号,名称,单位) "
                        "VALUES (?,?,?,?,?,?)", rows)
        con.commit()
        total += len(rows)
        print("%s 完成 %d 条（%d 页）" % (a.book, len(rows), d.page_count), flush=True)
    con.close()
    print("合计", total)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
