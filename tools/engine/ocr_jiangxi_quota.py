# -*- coding: utf-8 -*-
"""OCR 江西省 2017 定额书（市政/安装/房建）→ 定额编号 + 名称 + 计量单位。

背景：2017 定额 PDF 的文本层是私有字体编码（乱码），只能用 OCR。
策略：按页 OCR，用文字框的 x 中心把「定额编号」列与下方「名称/单位」列对齐。

用法：
    python tools/engine/ocr_jiangxi_quota.py --book 市政 [--volumes 1,2] [--pages 20]
"""
from __future__ import annotations

import glob
import importlib.util
import io
import json
import os
import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def _runtime_installed(name: str = "onnxruntime") -> bool:
    """site-packages 里是否已有可用的二进制包（排除 _pylibs2 自身）。"""
    try:
        spec = importlib.util.find_spec(name)
    except (ImportError, ValueError):
        return False
    origin = getattr(spec, "origin", "") or ""
    return spec is not None and "_pylibs2" not in origin


def _legacy_inject_path(py_version, runtime_available: bool, root):
    """_pylibs2 只在 cp312 且 site-packages 无运行时作后备；不 insert。"""
    if tuple(py_version[:2]) != (3, 12):
        return None
    if runtime_available:
        return None
    legacy = Path(root) / "_pylibs2"
    return legacy if legacy.is_dir() else None


_LEGACY = _legacy_inject_path(sys.version_info, _runtime_installed(), ROOT)
if _LEGACY is not None:
    sys.path.append(str(_LEGACY))
sys.stdout.reconfigure(encoding="utf-8")

import numpy as np          # noqa: E402
import pymupdf              # noqa: E402
from PIL import Image       # noqa: E402
from rapidocr_onnxruntime import RapidOCR  # noqa: E402

BOOKS = r"D:/dsh/计价软件/standards/jiangxi2017"
DB = r"D:/dsh/计价软件/out/sjms_quota.sqlite"
CODE = re.compile(r"^\d{1,2}(?:-\d{1,3}){1,2}$")
CODE_NUM = re.compile(r"^\d{4,6}$")


def ocr_page(eng, page) -> list[tuple[str, float]]:
    pix = page.get_pixmap(dpi=200)
    im = np.array(Image.open(io.BytesIO(pix.tobytes("png"))))
    res, _ = eng(im)
    out = []
    for box, txt, score in (res or []):
        cx = sum(p[0] for p in box) / 4.0
        cy = sum(p[1] for p in box) / 4.0
        out.append((txt.strip(), cx, cy, float(score)))
    return out


FEE_LABEL = {"人工费": "人工费", "材料费": "材料费", "机械费": "机械费", "基价": "基价",
             "合价": "基价", "单价": "基价"}


def _fee_rows(items, cy_lo, cy_hi):
    """在页面下半部分找「人工费/材料费/机械费/基价」行，返回 [(key, y)]。"""
    out = []
    short = {"人工": "人工费", "材料": "材料费", "机械": "机械费"}
    for t, cx, cy, *_ in items:
        if not (cy_lo <= cy <= cy_hi):
            continue
        tt = t.replace("（元）", "").replace("(元)", "").strip()
        for k, v in FEE_LABEL.items():
            if tt == k:
                out.append((v, cy))
        if tt in short:                       # 「人工」+「费（元）」被切成两段
            for t2, cx2, cy2, *_ in items:
                if abs(cy2 - cy) <= 12 and 60 <= cx2 - cx <= 220 and "费" in t2:
                    out.append((short[tt], cy))
                    break
    return out


def _value_at(items, x, y, tol=18, x_tol=55):
    best = None
    for t, cx, cy, *_ in items:
        if abs(cy - y) <= tol and abs(cx - x) <= x_tol:
            try:
                v = float(t.replace(",", "").replace(" ", ""))
            except ValueError:
                continue
            if best is None or abs(cx - x) < abs(best[0] - x):
                best = (cx, v)
    return None if best is None else best[1]


def parse_page(items) -> list[dict]:
    """同页：编号所在列的下方多行文字合并为名称；页面「计量单位：X」作为单位。"""
    unit_page = ""
    for t, cx, cy, _ in items:
        m = re.search(r"计量单位[:：]?\s*([0-9]*\s?[a-zA-Z0-9²³㎡m]+)", t)
        if m:
            unit_page = m.group(1).replace(" ", "")
            break
    code_re = CODE_NUM if os.environ.get("OCR_CODE_STYLE") == "numeric" else CODE
    codes = [(t, cx, cy) for t, cx, cy, _ in items if code_re.match(t)]
    if not codes:
        return []
    drops = re.compile(r"定额编号|计量单位|工作内容|单位|单价|合价|人工费|材料费|机械费|管理费|利润|编码|项目")
    # 左侧「子目标签」列（两种版式）：x 明显偏左；或与编号行同一 y 带的行标签（房建/园林版式）
    band = [t for t, cx, cy, _ in items
            if any(abs(cy - c[2]) < 14 for c in codes)
            and len(re.findall(r"[\u4e00-\u9fff]", t)) >= 2
            and cx < min(c[1] for c in codes) - 40
            and not drops.search(t)]
    band_label = (band[0] if band else "").strip()
    min_cx = min(c[1] for c in codes)
    cy_lo, cy_hi = min(c[2] for c in codes) - 80, max(c[2] for c in codes) + 320
    labels = sorted(((cy, t) for t, cx, cy, _ in items
                     if cx < min_cx - 110 and cy_lo < cy < cy_hi
                     and 2 <= len(t) <= 16 and "。" not in t and "，" not in t
                     and not re.match(r"^[\d\.、]", t)
                     and not drops.search(t)
                     and len(re.findall(r"[\u4e00-\u9fff]", t)) >= 2),
                    key=lambda x: (-len(x[1]), x[0]))[:2]
    label = " ".join([band_label] + [t for _, t in labels[:2]]).strip()
    label = re.sub(r"费\s?\(元\)|价（元）|\(元\)|（元）|单\s?位|项\s?目", " ", label).strip()
    texts = [(t, cx, cy) for t, cx, cy, _ in items if not CODE.match(t)]
    rows = []
    for code, cx, cy in codes:
        parts = []
        for t, tx, ty in texts:
            if abs(tx - cx) > 90:
                continue
            if not (cy < ty < cy + 320):
                continue
            if drops.search(t) or not re.search(r"[\u4e00-\u9fff]|\d", t):
                continue
            parts.append((ty, t))
        parts.sort()
        raw = " ".join(x[1] for x in parts[:3]).strip()
        raw = re.sub(r"\d+\.\d+|\b\d{2,}\b", " ", raw)          # 去掉基价/工日数字
        raw = re.sub(r"费\s?\(元\)|价（元）|\(元\)|（元）|单\s?位|项\s?目|定\s?额\s?编\s?号", " ", raw)
        raw = re.sub(r"^[、,，。.\s]+", "", raw)
        name = re.sub(r"\s{2,}", " ", raw).strip()
        if label and label[:4] not in name:
            name = (label + " " + name).strip()
        rows.append({"code": code, "name": name, "unit": unit_page,
                     "fees": _page_fees(items, cx, cy)})
    return rows


def _blocks(codes):
    """按 y 把编号行切成块：每块 = 一个编号行到下一个编号行之间。"""
    cs = sorted(codes, key=lambda c: c[2])
    out = []
    for i, c in enumerate(cs):
        hi = cs[i + 1][2] - 10 if i + 1 < len(cs) else c[2] + 1800
        out.append((c[2], hi))
    return out


def _page_fees(items, x, code_y):
    """块内三费行取数：优先在编号行下方、本块范围内找标签行。"""
    rows = _fee_rows(items, code_y + 60, code_y + 1750)
    out = {}
    for key, y in rows:
        v = _value_at(items, x, y, tol=26, x_tol=70)
        if v is not None and key not in out:
            out[key] = v
    return out


def main() -> int:
    book = "市政"
    vols = None
    limit = 0
    for i, a in enumerate(sys.argv):
        if a == "--book":
            book = sys.argv[i + 1]
        if a == "--volumes":
            vols = sys.argv[i + 1].split(",")
        if a == "--pages":
            limit = int(sys.argv[i + 1])
    alias = {"房建": "房屋建筑", "安装": "通用安装",
             "机械台班": "施工机械台班", "仪表台班": "仪器仪表台班"}
    pat = alias.get(book, book)
    files = sorted(glob.glob(os.path.join(BOOKS, "*%s*" % pat)))
    if book in ("机械台班", "仪表台班"):
        pass                    # 台班定额书名不含「消耗量定额」
    else:
        files = [f for f in files if "消耗量定额" in f]
    CN = {"1": "一", "2": "二", "3": "三", "4": "四", "5": "五", "6": "六", "7": "七",
          "8": "八", "9": "九", "10": "十", "11": "十一", "12": "十二"}
    if vols:
        want = [CN.get(v, v) for v in vols]
        files = [f for f in files if any(("第%s册" % c) in f for c in want)]
    eng = RapidOCR()
    con = sqlite3.connect(DB)
    con.execute("""CREATE TABLE IF NOT EXISTS quota_book_ocr(
        书 TEXT, 册 TEXT, 页 INTEGER, 编号 TEXT, 名称 TEXT, 单位 TEXT)""")
    total = 0
    for f in files:
        vol = re.search(r"第(.+?)册", os.path.basename(f))
        vol = vol.group(1) if vol else "?"
        d = pymupdf.open(f)
        pages = d.page_count if not limit else min(limit, d.page_count)
        rows = []
        for pno in range(pages):
            try:
                items = ocr_page(eng, d[pno])
                for r in parse_page(items):
                    fees = r.get("fees") or {}
                    rows.append((book, vol, pno + 1, r["code"], r["name"], r["unit"],
                                 fees.get("人工费"), fees.get("材料费"),
                                 fees.get("机械费"), fees.get("基价")))
            except Exception as exc:
                print("页 %d OCR 失败：%s" % (pno + 1, exc), flush=True)
            if (pno + 1) % 10 == 0:
                print("  %s 第%s册 已处理 %d/%d 页，累计条目 %d"
                      % (book, vol, pno + 1, pages, len(rows)), flush=True)
        con.executemany(
            "INSERT INTO quota_book_ocr(书,册,页,编号,名称,单位,人工费,材料费,机械费,基价) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)", rows)
        con.commit()
        total += len(rows)
        print("册 %s 完成：%d 条" % (vol, len(rows)), flush=True)
    con.close()
    print("OCR 合计", total, "条")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
