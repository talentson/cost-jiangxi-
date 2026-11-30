# -*- coding: utf-8 -*-
"""按页 OCR 2017/2023 书，提取「计量单位」与「子目名候选」，供 quota_2017_full 回填。

可断点续跑：已处理的 (书,册,页) 跳过。
"""
from __future__ import annotations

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
CN = {"第一册": "一", "第二册": "二", "第三册": "三", "第四册": "四", "第五册": "五",
      "第六册": "六", "第七册": "七", "第八册": "八", "第九册": "九", "第十册": "十",
      "第十一册": "十一", "第十二册": "十二"}
UNIT = re.compile(r"计量单位[:：]\s*([^\s，。]{1,8})")
CODE = re.compile(r"^\d{1,2}(?:-\d{1,3}){1,2}$")
DROP = re.compile(r"定额|项目|单位|名称|编号|单价|合价|合计|人工费|材料费|机械费|基价|消耗量|其中")


def pdf_for(book: str, vol: str) -> str | None:
    key = {"安装": "通用安装", "市政": "市政", "房建": "房屋建筑"}.get(book)
    if not key:
        return None
    for f in glob.glob(os.path.join(STD, "*.pdf")):
        b = os.path.basename(f)
        if key not in b:
            continue
        if not vol or vol in ("-", ""):
            return f
        if CN.get(vol) or True:
            if any(k in b for k in CN if CN[k] == vol):
                return f
    return None


def page_info(eng, page) -> tuple[str, str]:
    pix = page.get_pixmap(dpi=200)
    im = np.array(Image.open(io.BytesIO(pix.tobytes("png"))))
    res, _ = eng(im)
    items = []
    for box, txt, _s in (res or []):
        cx = sum(p[0] for p in box) / 4
        cy = sum(p[1] for p in box) / 4
        items.append((txt.strip(), cx, cy))
    unit = ""
    for t, _x, _y in items:
        m = UNIT.search(t)
        if m:
            unit = m.group(1)
            break
    code_y = min((cy for t, _x, cy in items if CODE.match(t)), default=None)
    cands = []
    for t, cx, cy in items:
        if len(re.findall(r"[\u4e00-\u9fff]", t)) < 3:
            continue
        if DROP.search(t) or CODE.match(t):
            continue
        if code_y is not None and cy < code_y - 8:
            cands.append((cy, cx, t))
    cands.sort()
    best = ""
    for _cy, _cx, t in cands[-3:]:
        if len(t) <= 30:
            best = t
    return unit, best


def main() -> int:
    con = sqlite3.connect(DB)
    con.execute("""CREATE TABLE IF NOT EXISTS quota_2017_page(
        书 TEXT, 册 TEXT, 页 INT, 计量单位 TEXT, 候选名 TEXT, PRIMARY KEY(书,册,页))""")
    done = {(r[0], r[1], r[2]) for r in con.execute(
        "SELECT 书, 册, 页 FROM quota_2017_page")}
    todo = [r for r in con.execute(
        "SELECT 书, 册, 页, COUNT(*) FROM quota_2017_full GROUP BY 书, 册, 页 "
        "ORDER BY 书, 册, 页") if (r[0], r[1], r[2]) not in done]
    print("待处理页", len(todo), flush=True)
    eng = RapidOCR()
    cache: dict[str, pymupdf.Document] = {}
    for i, (book, vol, page, n) in enumerate(todo, start=1):
        path = pdf_for(book, vol or "")
        if not path:
            continue
        doc = cache.get(path)
        if doc is None:
            doc = pymupdf.open(path)
            cache[path] = doc
        if page < 1 or page > doc.page_count:
            continue
        try:
            unit, name = page_info(eng, doc[page - 1])
            con.execute("INSERT OR REPLACE INTO quota_2017_page VALUES (?,?,?,?,?)",
                        (book, vol or "", page, unit, name))
            if i % 25 == 0:
                con.commit()
                print("  %d/%d  %s %s p%d %s|%s" % (i, len(todo), book, vol, page,
                                                    unit[:6], name[:16]), flush=True)
        except Exception as exc:
            print("  页失败", book, vol, page, exc, flush=True)
    con.commit()
    n = con.execute("SELECT COUNT(*) FROM quota_2017_page").fetchone()[0]
    con.close()
    print("完成，页面表 %d 行" % n)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
