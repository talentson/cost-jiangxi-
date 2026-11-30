# -*- coding: utf-8 -*-
"""专用 OCR 线：只识别「需要的资料」——2017/2023 定额书里缺名称/缺单位的页。

与主流程解耦：自带任务队列、断点续跑、优先级、状态查询、结果回填。

用法：
    python tools/engine/ocr_line.py --enqueue                 # 生成/刷新任务队列
    python tools/engine/ocr_line.py --run --limit 300          # 跑队列（可反复跑，自动续）
    python tools/engine/ocr_line.py --run --book 安装 --limit 200
    python tools/engine/ocr_line.py --status
    python tools/engine/ocr_line.py --backfill                 # 结果回填 quota_2017_full
"""
from __future__ import annotations

import argparse
import glob
import io
import os
import re
import sqlite3
import sys
import time

sys.path.insert(0, r"D:/dsh/计价软件/_pylibs2")
sys.stdout.reconfigure(encoding="utf-8")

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
DROP = re.compile(r"定额|项目|单位|名称|编号|单价|合价|合计|人工费|材料费|机械费|基价|消耗量|"
                  r"其中|工作内容|说明|计量")
BAD_NAME = ("定额", "项目", "元)", "单价", "合价")


def db():
    con = sqlite3.connect(DB, timeout=30)
    con.execute("""CREATE TABLE IF NOT EXISTS ocr_task(
        书 TEXT, 册 TEXT, 页 INT, 优先级 INT DEFAULT 0, 状态 TEXT DEFAULT 'pending',
        尝试 INT DEFAULT 0, 更新 TEXT, PRIMARY KEY(书,册,页))""")
    con.execute("""CREATE TABLE IF NOT EXISTS quota_2017_page(
        书 TEXT, 册 TEXT, 页 INT, 计量单位 TEXT, 候选名 TEXT, 规格 TEXT, 原始行 TEXT,
        PRIMARY KEY(书,册,页))""")
    for col in ("规格", "原始行"):
        try:
            con.execute("ALTER TABLE quota_2017_page ADD COLUMN %s TEXT" % col)
        except sqlite3.OperationalError:
            pass
    return con


def _gap_books(con) -> dict[str, int]:
    """按当前真实工程「无方案清单」统计各专业缺口数，用于给 OCR 任务加权。"""
    try:
        rows = con.execute(
            "SELECT substr(清单编码,1,2) AS p, COUNT(*) FROM gbq_project_boq "
            "WHERE trim(ifnull(清单编码,''))<>'' GROUP BY p").fetchall()
    except sqlite3.OperationalError:
        return {}
    prof = {"01": "房建", "02": "房建", "03": "安装", "04": "市政", "05": "市政"}
    out: dict[str, int] = {}
    for p, n in rows:
        b = prof.get(str(p)[:2])
        if b:
            out[b] = out.get(b, 0) + int(n)
    return out


def enqueue() -> dict:
    con = db()
    try:
        gaps = _gap_books(con)
        rows = con.execute("""
            SELECT 书, 册, 页,
                   SUM(CASE WHEN length(trim(名称))<4 OR 名称 LIKE '定额%' OR 名称 LIKE '项目%'
                            THEN 1 ELSE 0 END) AS bad_name,
                   SUM(CASE WHEN trim(ifnull(单位,''))='' THEN 1 ELSE 0 END) AS bad_unit
            FROM quota_2017_full GROUP BY 书, 册, 页""").fetchall()
        done = {(r[0], r[1], r[2]) for r in con.execute("SELECT 书,册,页 FROM quota_2017_page")}
        added = 0
        for book, vol, page, bad_name, bad_unit in rows:
            if (book, vol, page) in done:
                continue
            pri = int((bad_name or 0) * 2 + (bad_unit or 0))
            pri += min(30, (gaps.get(book, 0) // 5))     # 业务缺口专业优先
            con.execute("INSERT OR REPLACE INTO ocr_task(书,册,页,优先级,状态,尝试) "
                        "VALUES (?,?,?,?,COALESCE((SELECT 状态 FROM ocr_task WHERE 书=? AND 册=? AND 页=?),'pending'),"
                        "COALESCE((SELECT 尝试 FROM ocr_task WHERE 书=? AND 册=? AND 页=?),0))",
                        (book, vol, page, pri, book, vol, page, book, vol, page))
            added += 1
        con.commit()
        total = con.execute("SELECT COUNT(*) FROM ocr_task").fetchone()[0]
    finally:
        con.close()
    return {"queued": total, "added": added, "gap_weights": gaps}


def status() -> dict:
    con = db()
    try:
        rows = con.execute("SELECT 状态, COUNT(*) FROM ocr_task GROUP BY 状态").fetchall()
        pages = con.execute("SELECT COUNT(*) FROM quota_2017_page").fetchone()[0]
        with_unit = con.execute(
            "SELECT COUNT(*) FROM quota_2017_page WHERE trim(ifnull(计量单位,''))<>''").fetchone()[0]
        with_name = con.execute(
            "SELECT COUNT(*) FROM quota_2017_page WHERE trim(ifnull(候选名,''))<>''").fetchone()[0]
    finally:
        con.close()
    return {"tasks": dict(rows), "pages_done": pages,
            "with_unit": with_unit, "with_name": with_name}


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
        if any(k in b for k in CN if CN[k] == vol):
            return f
    return None


def page_read(eng, page) -> tuple[str, str, str, str]:
    import numpy as np
    import pymupdf  # noqa: F401
    from PIL import Image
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
    names, specs = [], []
    for t, cx, cy in items:
        cjk = len(re.findall(r"[\u4e00-\u9fff]", t))
        if cjk < 2 or CODE.match(t):
            continue
        if UNIT.search(t):
            continue
        if code_y is not None and cy < code_y - 8 and not DROP.search(t):
            names.append((cy, cx, t))
        elif re.search(r"[（(].*?[)）]|直径|重量|厚度|断面|规格|以内|mm|kW|m3|m2", t):
            specs.append(t)
    names.sort()
    best = ""
    for _cy, _cx, t in names[-3:]:
        if 3 <= len(t) <= 30:
            best = t
    spec = ""
    if specs:
        spec = max(specs, key=len)[:30]
    raw = " | ".join(t for t, _x, _y in items[:12])
    return unit, best, spec, raw


def run(limit: int = 200, book: str = "", retry_failed: bool = False) -> dict:
    import pymupdf
    from rapidocr_onnxruntime import RapidOCR
    con = db()
    where = "状态='pending'"
    args: list = []
    if retry_failed:
        where = "状态 IN ('pending','failed')"
    if book:
        where += " AND 书=?"
        args.append(book)
    tasks = con.execute(
        "SELECT 书,册,页 FROM ocr_task WHERE %s ORDER BY 优先级 DESC, 书, 册, 页 LIMIT ?" % where,
        (*args, limit)).fetchall()
    if not tasks:
        con.close()
        return {"ran": 0, "note": "队列已空"}
    eng = RapidOCR()
    docs: dict[str, object] = {}
    ran = failed = 0
    for book_, vol, page in tasks:
        path = pdf_for(book_, vol or "")
        con.execute("UPDATE ocr_task SET 状态='running', 更新=? WHERE 书=? AND 册=? AND 页=?",
                    (time.strftime("%Y-%m-%d %H:%M:%S"), book_, vol, page))
        con.commit()
        if not path:
            con.execute("UPDATE ocr_task SET 状态='failed', 尝试=尝试+1 WHERE 书=? AND 册=? AND 页=?",
                        (book_, vol, page))
            con.commit()
            failed += 1
            continue
        doc = docs.get(path)
        if doc is None:
            doc = pymupdf.open(path)
            docs[path] = doc
        try:
            if 1 <= page <= doc.page_count:
                unit, name, spec, raw = page_read(eng, doc[page - 1])
                con.execute("INSERT OR REPLACE INTO quota_2017_page"
                            "(书,册,页,计量单位,候选名,规格,原始行) VALUES (?,?,?,?,?,?,?)",
                            (book_, vol, page, unit, name, spec, raw))
                con.execute("UPDATE ocr_task SET 状态='done', 更新=? "
                            "WHERE 书=? AND 册=? AND 页=?",
                            (time.strftime("%Y-%m-%d %H:%M:%S"), book_, vol, page))
            else:
                con.execute("UPDATE ocr_task SET 状态='failed' WHERE 书=? AND 册=? AND 页=?",
                            (book_, vol, page))
                failed += 1
        except Exception:
            con.execute("UPDATE ocr_task SET 状态='failed', 尝试=尝试+1 WHERE 书=? AND 册=? AND 页=?",
                        (book_, vol, page))
            failed += 1
        ran += 1
        if ran % 20 == 0:
            con.commit()
            print("  %d/%d  %s %s p%d %s|%s" % (ran, len(tasks), book_, vol, page,
                                                unit[:6], name[:16]), flush=True)
    con.commit()
    con.close()
    return {"ran": ran, "failed": failed}


def backfill() -> dict:
    """用页面 OCR 结果回填 quota_2017_full：单位优先、名称仅在不合格时替换。"""
    con = db()
    try:
        rows = con.execute("""
            SELECT f.rowid, f.书, f.册, f.页, f.名称, f.单位, p.计量单位, p.候选名, p.规格
            FROM quota_2017_full f JOIN quota_2017_page p
              ON p.书=f.书 AND p.册=f.册 AND p.页=f.页""").fetchall()
        filled_unit = filled_name = 0
        for rid, book, vol, page, name, unit, punit, pname, pspec in rows:
            new_unit = unit
            if not (unit or "").strip() and (punit or "").strip():
                new_unit = punit.strip()
                filled_unit += 1
            new_name = name
            bad = (not name) or len(name.strip()) < 4 or name.startswith(BAD_NAME)
            if bad and (pname or "").strip():
                cand = pname.strip()
                if pspec and pspec not in cand:
                    cand = "%s %s" % (cand, pspec)
                new_name = cand[:40]
                filled_name += 1
            if (new_unit, new_name) != (unit, name):
                con.execute("UPDATE quota_2017_full SET 单位=?, 名称=?, "
                            "来源=来源||'+OCR页' WHERE rowid=?",
                            (new_unit, new_name, rid))
        con.commit()
        n_ok = con.execute("""
            SELECT COUNT(*) FROM quota_2017_full
            WHERE length(trim(名称))>=4 AND 名称 NOT LIKE '定额%' AND 名称 NOT LIKE '项目%'
              AND 名称 NOT LIKE '元)%'""").fetchone()[0]
        total = con.execute("SELECT COUNT(*) FROM quota_2017_full").fetchone()[0]
        unit_ok = con.execute(
            "SELECT COUNT(*) FROM quota_2017_full WHERE trim(ifnull(单位,''))<>''").fetchone()[0]
    finally:
        con.close()
    return {"filled_unit": filled_unit, "filled_name": filled_name,
            "name_ok": n_ok, "name_ratio": round(n_ok / max(total, 1), 3),
            "unit_ok": unit_ok, "unit_ratio": round(unit_ok / max(total, 1), 3)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--enqueue", action="store_true")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--backfill", action="store_true")
    ap.add_argument("--limit", type=int, default=200)
    ap.add_argument("--book", default="")
    ap.add_argument("--retry-failed", action="store_true")
    a = ap.parse_args()
    if a.enqueue:
        print("enqueue", enqueue())
    if a.run:
        print("run", run(a.limit, a.book, a.retry_failed))
    if a.backfill:
        print("backfill", backfill())
    if a.status or not any((a.enqueue, a.run, a.backfill)):
        print("status", status())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
