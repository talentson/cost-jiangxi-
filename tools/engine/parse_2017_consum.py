# -*- coding: utf-8 -*-
"""2017 定额消耗量重建（纯 OCR + 列坐标对齐）。

版式：编号行给出各子目列的 x 中心；材料行的 x<单价列 是「名称+单位」，
其后按 x 对齐的数字依次为「单价」与各子目的消耗量。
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
sys.stdout.reconfigure(encoding="utf-8")

import numpy as np
import pymupdf
from PIL import Image
from rapidocr_onnxruntime import RapidOCR

ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out"))
DB = os.path.join(ROOT, "sjms_quota.sqlite")
STD = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                   "standards", "jiangxi2017")
CODE = re.compile(r"^\d{1,2}(?:-\d{1,3}){1,2}$")
NUM = re.compile(r"^-?\d+(?:\.\d+)?$")
UNIT = re.compile(r"^(工日|台班|kg|t|m|m2|m3|m²|m³|个|只|套|张|根|块|樘|组|处|座|副|桶|卷|m2·次)$")


def blocks(eng, page):
    pix = page.get_pixmap(dpi=200)
    im = np.array(Image.open(io.BytesIO(pix.tobytes("png"))))
    res, _ = eng(im)
    sc = im.shape[0] / page.rect.height
    out = []
    for box, txt, _s in (res or []):
        cx = sum(p[0] for p in box) / 4 / sc
        cy = sum(p[1] for p in box) / 4 / sc
        out.append({"x": cx, "y": cy, "t": txt.strip()})
    return out


def parse_page(eng, page) -> list[dict]:
    bs = blocks(eng, page)
    # 编号行：同一 y 上出现 >=2 个编号
    by_y: dict[int, list] = {}
    for b in bs:
        by_y.setdefault(round(b["y"] / 4) * 4, []).append(b)
    code_y, cols, codes = None, [], []
    for y in sorted(by_y):
        cs = [b for b in by_y[y] if CODE.match(b["t"])]
        if len(cs) >= 2:
            code_y = y
            cs_sorted = sorted(cs, key=lambda b: b["x"])
            cols = [b["x"] for b in cs_sorted]
            codes = [b["t"] for b in cs_sorted]
            break
    if not cols:
        return []
    out = []
    for y in sorted(by_y):
        if y <= code_y:
            continue
        row = sorted(by_y[y], key=lambda b: b["x"])
        units = [b for b in row if UNIT.match(b["t"])]
        if not units:
            continue
        u = units[0]
        names = [b["t"] for b in row if b["x"] < u["x"] and not NUM.match(b["t"])]
        nums = [b for b in row if b["x"] > u["x"] and NUM.match(b["t"])]
        if not names or not nums:
            continue
        price = float(nums[0]["t"])
        qtys = {}
        for nb in nums[1:]:
            # 归到最近的子目列
            j = min(range(len(cols)), key=lambda i: abs(cols[i] - nb["x"]))
            if abs(cols[j] - nb["x"]) <= 45:
                qtys[j] = float(nb["t"])
        nm = "".join(names)[:24]
        for pre in ("人工", "材料", "机械", "人", "材", "机"):
            if nm.startswith(pre) and len(nm) > len(pre) + 1:
                nm = nm[len(pre):]
                break
        out.append({"name": nm, "unit": u["t"], "price": price,
                    "qtys": qtys, "cols": cols, "codes": codes})
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pattern", default="*市政*第一册*.pdf")
    ap.add_argument("--book", default="市政")
    ap.add_argument("--start", type=int, default=28)
    ap.add_argument("--pages", type=int, default=8)
    a = ap.parse_args()
    files = glob.glob(os.path.join(STD, a.pattern))
    if not files:
        print("未找到 PDF")
        return 1
    eng = RapidOCR()
    doc = pymupdf.open(files[0])
    rows, mat = [], 0
    for pno in range(a.start - 1, min(a.start - 1 + a.pages, doc.page_count)):
        got = parse_page(eng, doc[pno])
        mat += len(got)
        for g in got:
            for j, q in g["qtys"].items():
                code = g["codes"][j] if j < len(g["codes"]) else ""
                rows.append((a.book, pno + 1, code, g["name"], g["unit"], g["price"], q))
        print("  p%-2d 材料行 %d" % (pno + 1, len(got)), flush=True)
        if got:
            for g in got[:3]:
                print("     ", g["name"], g["unit"], g["price"], list(g["qtys"].items())[:3])
    doc.close()
    print("材料行 %d，展开 %d 条" % (mat, len(rows)))
    if rows:
        con = sqlite3.connect(DB)
        con.execute("""CREATE TABLE IF NOT EXISTS quota_consum_2017(
            书 TEXT, 页 INT, 定额编号 TEXT, 材料名 TEXT, 单位 TEXT, 单价 REAL, 数量 REAL)""")
        con.executemany("INSERT INTO quota_consum_2017 VALUES (?,?,?,?,?,?,?)", rows)
        con.commit()
        con.close()
        print("已入库")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
