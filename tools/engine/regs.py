# -*- coding: utf-8 -*-
"""规范/定额文本库：把本地 OCR 与网页文本索引成可检索的条文库（带页码与条号）。

来源：
- out/std/ocr_2024/建设工程工程量清单计价标准.ocr.txt（2024 清单计价标准，OCR）
- out/std/ocr_2013/GB 50500-2013 …ocr.txt（2013 清单计价规范，OCR）
- out/standards_txt/*.txt（费用定额、实施意见等网页正文）
产出：out/regs.sqlite（reg_doc / reg_chunk），支持按关键词、条号检索。
"""
from __future__ import annotations

import glob
import os
import re
import sqlite3

ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out"))
DB = os.path.join(ROOT, "regs.sqlite")
PAGE = re.compile(r"^={3,}\s*第\s*(\d+)\s*页\s*={3,}\s*$")
CLAUSE = re.compile(r"^\s*(\d{1,2}(?:\.\d{1,2}){1,3})\s+(.{0,60})$")
CHAP = re.compile(r"^\s*第[一二三四五六七八九十百]+章\s*(.{0,40})$")

SOURCES = [
    ("2024清单计价标准", "out/std/ocr_2024/*.ocr.txt"),
    ("2013清单计价规范", "out/std/ocr_2013/*.ocr.txt"),
    ("费用定额与实施文件", "out/standards_txt/*.txt"),
]


def _iter_pages(path: str):
    page = 0
    buf: list[str] = []
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            m = PAGE.match(line.rstrip())
            if m:
                if buf:
                    yield page, "".join(buf)
                page = int(m.group(1))
                buf = []
            else:
                buf.append(line)
    if buf:
        yield page, "".join(buf)


def _split_clauses(text: str):
    """把一页文本按条号切块；无条号时整页作为一块。"""
    lines = text.splitlines()
    cur_no, cur_title, cur = "", "", []
    out = []
    for line in lines:
        s = line.rstrip()
        m = CLAUSE.match(s)
        c = CHAP.match(s)
        if m:
            if cur:
                out.append((cur_no, cur_title, "\n".join(cur).strip()))
            cur_no, cur_title, cur = m.group(1), m.group(2).strip(), [s]
        elif c:
            if cur:
                out.append((cur_no, cur_title, "\n".join(cur).strip()))
            cur_no, cur_title, cur = "", c.group(1).strip(), [s]
        else:
            cur.append(s)
    if cur:
        out.append((cur_no, cur_title, "\n".join(cur).strip()))
    return [(n, t, b) for n, t, b in out if len(b) >= 8]


def build(force: bool = False) -> dict:
    if os.path.isfile(DB) and not force:
        con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
        try:
            n = con.execute("SELECT COUNT(*) FROM reg_chunk").fetchone()[0]
            docs = con.execute("SELECT COUNT(*) FROM reg_doc").fetchone()[0]
        finally:
            con.close()
        if n:
            return {"docs": docs, "chunks": n, "rebuilt": False}
    con = sqlite3.connect(DB)
    try:
        con.execute("DROP TABLE IF EXISTS reg_chunk")
        con.execute("DROP TABLE IF EXISTS reg_doc")
        con.execute("""CREATE TABLE reg_doc(
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, path TEXT, chars INT)""")
        con.execute("""CREATE TABLE reg_chunk(
            id INTEGER PRIMARY KEY AUTOINCREMENT, doc_id INT, doc TEXT, page INT,
            clause TEXT, title TEXT, body TEXT)""")
        docs = chunks = 0
        seen: set = set()
        for name, pat in SOURCES:
            base = os.path.dirname(ROOT)          # 仓库根（ROOT 是 out/）
            for path in glob.glob(os.path.join(base, pat)):
                if "stats" in os.path.basename(path):
                    continue
                text = ""
                rows = []
                for page, body in _iter_pages(path):
                    text += body
                    for no, title, blk in _split_clauses(body):
                        rows.append((page, no, title, blk))
                if not rows:
                    continue
                fname = os.path.basename(path).replace(".ocr.txt", "").replace(".txt", "")[:28]
                doc_name = "%s·%s" % (name, fname)
                cur = con.execute("INSERT INTO reg_doc(name, path, chars) VALUES (?,?,?)",
                                  (doc_name, path, len(text)))
                did = cur.lastrowid
                docs += 1
                keep = []
                for p_, no, t, b in rows:
                    if "目次" in (t or "") or len(b) < 20:
                        continue
                    key = (doc_name, p_, no, b[:40])
                    if key in seen:
                        continue
                    seen.add(key)
                    keep.append((did, doc_name, p_, no, t, b))
                con.executemany(
                    "INSERT INTO reg_chunk(doc_id, doc, page, clause, title, body) VALUES (?,?,?,?,?,?)",
                    keep)
                chunks += len(keep)
        con.commit()
    finally:
        con.close()
    return {"docs": docs, "chunks": chunks, "rebuilt": True}


def docs() -> list[dict]:
    build()
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute(
            "SELECT d.id, d.name, d.chars, COUNT(c.id) AS chunks FROM reg_doc d "
            "LEFT JOIN reg_chunk c ON c.doc_id=d.id GROUP BY d.id ORDER BY d.id")]
    finally:
        con.close()


def search(q: str, doc: str = "", clause: str = "", limit: int = 30) -> dict:
    build()
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    sql = "SELECT doc, page, clause, title, body FROM reg_chunk WHERE body LIKE ?"
    args: list = ["%" + (q or "") + "%"]
    if doc:
        sql += " AND doc LIKE ?"
        args.append("%" + doc + "%")
    if clause:
        sql += " AND clause LIKE ?"
        args.append(clause + "%")
    sql += " LIMIT ?"
    args.append(int(limit))
    try:
        rows = [dict(r) for r in con.execute(sql, args)]
    finally:
        con.close()
    return {"items": rows, "count": len(rows)}
