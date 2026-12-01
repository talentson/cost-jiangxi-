# -*- coding: utf-8 -*-
"""2017 消耗量重建（v2）：文本层取「编号 + 单价 + 各子目数量」（精确），OCR 只补「名称/单位」。

依据实测版式（文本层）：
    y=99   1-1-109  1-1-110 ...            ← 子目列 x 中心
    y=362  名称乱码(84) 单位(179) 854.78(215) 3.468(268) 4.131(315) ...  ← 单价 + 各列数量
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
UNIT = re.compile(r"^(工日|台班|kg|t|m|m2|m3|m²|m³|个|只|套|张|根|块|樘|组|处|座|副|桶|卷|m2·次|100m2|100m3|10m3|km)$")


def text_rows(page) -> dict[int, list[tuple[float, str]]]:
    rows: dict[int, list] = {}
    for b in page.get_text("dict")["blocks"]:
        for ln in b.get("lines", []):
            y = round(ln["bbox"][1])
            for sp in ln.get("spans", []):
                t = sp["text"].strip()
                if t:
                    rows.setdefault(y, []).append((round(sp["bbox"][0], 1), t))
    return {y: sorted(v) for y, v in rows.items()}


def ocr_by_y(eng, page) -> dict[int, list[tuple[float, str]]]:
    pix = page.get_pixmap(dpi=200)
    im = np.array(Image.open(io.BytesIO(pix.tobytes("png"))))
    res, _ = eng(im)
    sc = im.shape[0] / page.rect.height
    out: dict[int, list] = {}
    for box, txt, _s in (res or []):
        cx = sum(p[0] for p in box) / 4 / sc
        cy = sum(p[1] for p in box) / 4 / sc
        out.setdefault(round(cy), []).append((round(cx, 1), txt.strip()))
    return out


def parse_page(eng, page) -> list[dict]:
    trows = text_rows(page)
    orows = ocr_by_y(eng, page)
    # 编号行
    code_y, cols, codes = None, [], []
    for y in sorted(trows):
        cs = [(x, t) for x, t in trows[y] if CODE.match(t)]
        if len(cs) >= 1:
            cs.sort()
            code_y = y
            cols = [x for x, _ in cs]
            codes = [t for _, t in cs]
            # 列数不足时，用随后含最多数字的行（基价行）的 x 补齐列中心
            for y2 in sorted(trows):
                if y2 <= y or y2 - y > 60:
                    continue
                nums2 = [(x, t) for x, t in trows[y2] if NUM.match(t)]
                if len(nums2) > len(cols):
                    nums2.sort()
                    cols = [x for x, _ in nums2]
                    codes = codes + [""] * (len(cols) - len(codes))
                    break
            # 编号数 < 列数：按最后一个有效编号尾数递推补齐
            if len(codes) < len(cols):
                m = None
                for c in reversed(codes):
                    m = re.match(r"^(.*?)(\d+)$", c or "")
                    if m:
                        break
                if m:
                    pre, num = m.group(1), int(m.group(2))
                    idx = max((i for i, c in enumerate(codes) if c), default=-1)
                    for k in range(idx + 1, len(codes)):
                        num += 1
                        codes[k] = "%s%d" % (pre, num)
                    while len(codes) < len(cols):
                        num += 1
                        codes.append("%s%d" % (pre, num))
            # 硬校验：编号数必须等于列数，否则整页跳过（宁缺不错）
            if len(codes) != len(cols):
                return []
            break
    if not cols:
        return []
    res = []
    for y in sorted(trows):
        if y <= code_y + 10:
            continue
        cells = trows[y]
        nums = [(x, float(t)) for x, t in cells if NUM.match(t)]
        if len(nums) < 2:
            continue
        # 单价 = 第一个数字且 x 在最左侧数字
        nums.sort()
        if not nums:
            continue
        # 有独立单价列（在子目列左侧 30pt 外）才取单价；否则全部视为各子目数量
        has_price_col = nums[0][0] <= cols[0] - 30
        price_x = nums[0][0] if has_price_col else cols[0] - 40
        price = nums[0][1] if has_price_col else None
        qtys = {}
        qnums = nums[1:] if has_price_col else nums
        if len(qnums) == len(cols):
            # 数量个数与子目数一致：按顺序分配（列宽差异不影响）
            qtys = {i: v for i, (x, v) in enumerate(qnums)}
        else:
            for x, v in qnums:
                j = min(range(len(cols)), key=lambda i: abs(cols[i] - x))
                if abs(cols[j] - x) <= 45:
                    qtys[j] = v
        if not qtys:
            continue
        # OCR 补名称/单位（同一 y ±4）
        name, unit = "", ""
        for oy in orows:
            if abs(oy - y) > 5:
                continue
            for ox, t in sorted(orows[oy]):
                if UNIT.match(t) and not unit:
                    unit = t
                elif ox < price_x and t and not NUM.match(t) and not UNIT.match(t) and not name:
                    name = t
            break
        # 只保留真正的人材机行：名称≥3 字且带单位（排除基价/人工费/材料费汇总行）
        if len(name) < 3 or not unit:
            continue
        res.append({"name": name[:24], "unit": unit, "price": price,
                    "qtys": qtys, "codes": codes})
    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pattern", default="*市政*第一册*.pdf")
    ap.add_argument("--book", default="市政一")
    ap.add_argument("--start", type=int, default=1)
    ap.add_argument("--pages", type=int, default=8)
    ap.add_argument("--no-write", action="store_true")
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
        if got and pno < a.start + 1:
            for g in got[:3]:
                print("     ", g["name"], "|", g["unit"], "|", g["price"], "|",
                      [(g["codes"][j] if j < len(g["codes"]) else "", q) for j, q in list(g["qtys"].items())[:3]])
    doc.close()
    print("材料行 %d，展开 %d 条" % (mat, len(rows)))
    if not a.no_write and rows:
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
