# -*- coding: utf-8 -*-
"""从 2017/2023 定额书 PDF 的**文本层**直取基价与三费（不走 OCR）。

原理：书的文字是私有编码（中文乱码），但**数字与编号是正常 ASCII**；
定额表版式固定：编号行 → 基价行 → 人工费行 → 材料费行（机械费 = 基价−人工−材料）。
因此按 y 行分组、x 列对齐即可取数，且可用「人工+材料+机械=基价」自校验。
"""
from __future__ import annotations

import argparse
import glob
import os
import re
import sqlite3
import sys

import pymupdf

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out"))
DB = os.path.join(ROOT, "sjms_quota.sqlite")
STD = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                   "standards", "jiangxi2017")
CODE = re.compile(r"^\d{1,2}(?:-\d{1,3}){1,2}$")
NUM = re.compile(r"^-?\d+(?:\.\d+)?$")


def page_rows(page):
    """按 y 聚合成 [y, [(x, text)]]，只保留纯数字或编号。"""
    rows: dict[int, list[tuple[int, str]]] = {}
    for b in page.get_text("dict")["blocks"]:
        for ln in b.get("lines", []):
            y = round(ln["bbox"][1])
            for sp in ln.get("spans", []):
                t = sp["text"].strip()
                if not t:
                    continue
                if CODE.match(t) or NUM.match(t.replace(",", "")):
                    rows.setdefault(y, []).append((round(sp["bbox"][0]), t))
    return {y: sorted(v) for y, v in rows.items()}


def parse_page(page) -> list[dict]:
    rows = page_rows(page)
    ys = sorted(rows)
    code_y = None
    codes = []
    for y in ys:
        cand = [t for _, t in rows[y] if CODE.match(t)]
        if len(cand) >= 1:
            code_y, codes = y, cand
            break
    if not codes:
        return []
    below = [y for y in ys if y > code_y]
    if not below:
        return []

    def row_values(y):
        return [(x, float(t.replace(",", ""))) for x, t in rows[y]]

    # 基价行不一定是第一条数值行：逐行试，取「人工+材料(+机械)=基价」成立的那组
    base_y, base = None, []
    for cand_y in below[:5]:
        cand = row_values(cand_y)
        sample_x = cand[0][0]
        later = []
        for y in below:
            if cand_y < y <= cand_y + 100:
                got = [v for xx, v in row_values(y) if abs(xx - sample_x) <= 40]
                if got:
                    later.append((y, got[0]))
        # 允许多种版式：2 行（人工+材料）/3 行（+机械）/4 行（参数行在最前）
        for k in (2, 3, 4):
            if len(later) < k:
                continue
            tail = [v for _, v in later[:k]]
            if abs(cand[0][1] - sum(tail[-2:])) <= 0.06 or abs(cand[0][1] - sum(tail[-3:])) <= 0.06 \
                    or abs(cand[0][1] - sum(tail)) <= 0.06:
                base_y, base = cand_y, cand
                break
        if base_y is not None:
            break
    if base_y is None:
        base_y, base = below[0], row_values(below[0])
    out = []
    for i, (x, b) in enumerate(base):
        vals_found: list[float] = []
        for y in [yy for yy in below if yy > base_y]:
            if y - base_y > 90:            # 只在本表块内找
                break
            got = [v for xx, v in row_values(y) if abs(xx - x) <= 40]
            if not got:
                continue
            vals_found.append(got[0])
            if len(vals_found) >= 3:
                break
        if len(vals_found) < 2:
            continue
        labor, material = vals_found[0], vals_found[1]
        mech = round(b - labor - material, 2)
        if len(vals_found) >= 3:
            third = vals_found[2]
            if abs(third - mech) <= 0.05 or (mech < 0 and third > 0):
                mech = third
        ok = (labor > 0 or material > 0) and mech >= -0.05 and abs(labor + material + mech - b) <= 0.05
        out.append({"code": codes[i] if i < len(codes) else "", "base": b,
                    "labor": labor, "material": material, "mech": mech,
                    "status": "OK" if ok else "SUSPECT"})
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pattern", default="*市政*第一册*.pdf")
    ap.add_argument("--book", default="市政")
    ap.add_argument("--vol", default="一")
    ap.add_argument("--limit", type=int, default=0, help="只跑前 N 页（0=全本）")
    a = ap.parse_args()
    files = glob.glob(os.path.join(STD, a.pattern))
    if not files:
        print("未找到 PDF：", a.pattern)
        return 2
    con = sqlite3.connect(DB)
    con.execute("""CREATE TABLE IF NOT EXISTS quota_book_fee(
        书 TEXT, 册 TEXT, 页 INT, 编号 TEXT, 基价 REAL, 人工费 REAL, 材料费 REAL,
        机械费 REAL, 状态 TEXT)""")
    con.execute("DELETE FROM quota_book_fee WHERE 书=? AND 册=?", (a.book, a.vol))
    total = ok = 0
    for f in files:
        doc = pymupdf.open(f)
        pages = range(doc.page_count if not a.limit else min(a.limit, doc.page_count))
        rows = []
        for pno in pages:
            try:
                for r in parse_page(doc[pno]):
                    rows.append((a.book, a.vol, pno + 1, r["code"], r["base"], r["labor"],
                                 r["material"], r["mech"], r["status"]))
                    ok += 1 if r["status"] == "OK" else 0
            except Exception:
                continue
        con.executemany("INSERT INTO quota_book_fee VALUES (?,?,?,?,?,?,?,?,?)", rows)
        con.commit()
        total += len(rows)
        print("%s 完成 %d 条（%d 页）" % (os.path.basename(f)[:28], len(rows), doc.page_count))
    con.close()
    print("合计 %d 条，校验通过 %d（%.0f%%）" % (total, ok, 100.0 * ok / max(total, 1)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
