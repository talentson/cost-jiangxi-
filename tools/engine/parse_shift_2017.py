# -*- coding: utf-8 -*-
"""2017 机械/仪表台班费用定额：文本层直取台班单价（与三费同法）。

版式：编号行（9 位，如 990113030）→ 规格行 → 单价行 → 分项行。
取编号行之后第一个"多列数值行"作为台班单价。
"""
from __future__ import annotations

import collections
import glob
import os
import re
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
import pymupdf

ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out"))
DB = os.path.join(ROOT, "sjms_quota.sqlite")
STD = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                   "standards", "jiangxi2017")
CODE = re.compile(r"^\d{9}$")


def page_rows(page):
    rows = collections.defaultdict(list)
    for b in page.get_text("dict")["blocks"]:
        for ln in b.get("lines", []):
            y = round(ln["bbox"][1])
            for sp in ln.get("spans", []):
                t = sp["text"].strip()
                if not t:
                    continue
                if CODE.match(t) or re.match(r"^-?\d+(?:\.\d+)?$", t):
                    rows[y].append((round(sp["bbox"][0]), t))
    return {y: sorted(v) for y, v in rows.items()}


def parse(path: str, book: str) -> list[tuple]:
    doc = pymupdf.open(path)
    out = []
    for pno in range(doc.page_count):
        rows = page_rows(doc[pno])
        ys = sorted(rows)
        for i, y in enumerate(ys):
            codes = [t for _x, t in rows[y] if CODE.match(t)]
            if len(codes) < 2:
                continue
            # 编号行之后第一个数值行 → 台班单价
            price_row = None
            for y2 in ys[i + 1:]:
                if y2 - y > 80:
                    break
                cells = rows[y2]
                # 单价行特征：含小数
                if not any("." in t for _x, t in cells):
                    continue
                vals = [float(t) for _x, t in cells]
                if len(vals) >= len(codes) and all(v > 10 for v in vals[:len(codes)]):
                    price_row = cells
                    break
            if not price_row:
                continue
            prices = [float(t) for _x, t in price_row]
            for j, code in enumerate(codes):
                if j < len(prices):
                    out.append((book, pno + 1, code, round(prices[j], 2)))
    doc.close()
    return out


def main() -> int:
    files = []
    for pat, book in (("*机械台班费用定额*.pdf", "机械台班2017"),
                      ("*仪器仪表台班费用定额*.pdf", "仪表台班2017")):
        files += [(f, book) for f in glob.glob(os.path.join(STD, pat))]
    if not files:
        print("未找到台班费用定额 PDF")
        return 1
    con = sqlite3.connect(DB)
    con.execute("""CREATE TABLE IF NOT EXISTS quota_shift_2017(
        书 TEXT, 页 INT, 编号 TEXT, 台班单价 REAL)""")
    con.execute("DELETE FROM quota_shift_2017")
    total = 0
    for f, book in files:
        rows = parse(f, book)
        seen = set()
        uniq = []
        for r in rows:
            if r[2] in seen:
                continue
            seen.add(r[2])
            uniq.append(r)
        rows = uniq
        con.executemany("INSERT INTO quota_shift_2017 VALUES (?,?,?,?)", rows)
        con.commit()
        total += len(rows)
        print("%-28s %d 条" % (book, len(rows)))
    con.close()
    print("合计 %d 条台班单价入库" % total)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
