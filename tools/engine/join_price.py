# -*- coding: utf-8 -*-
"""把 quota_book_price 的基价回填进 quota_book（按书+归一化名称匹配，单位只作参考）。

名称归一化：只保留中文（去空格/标点/数字），避免两套解析的写法差异。
"""
from __future__ import annotations

import re
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:/dsh/计价软件/out/sjms_quota.sqlite"
UNIT = re.compile(r"^(10|100|1000)?(m2|m3|m|㎡|m²|m³|km|t|kg|个|座|处|套|台|组|根|株|棵|只|条|块|樘|次|项|元|丛|株)")


def norm(s: str) -> str:
    return re.sub(r"[^\u4e00-\u9fff]", "", s or "")


def main() -> int:
    con = sqlite3.connect(DB)
    # 1) 单位规整
    for rid, u in con.execute("SELECT rowid, 单位 FROM quota_book_price").fetchall():
        if not u:
            continue
        m = UNIT.match(u)
        nu = m.group(0) if m else u
        if nu != u:
            con.execute("UPDATE quota_book_price SET 单位=? WHERE rowid=?", (nu, rid))
    con.commit()
    # 2) 按书 + 归一化名称匹配
    prices: dict[str, dict[str, float]] = {}
    for book, name, price in con.execute("SELECT 书,名称,基价 FROM quota_book_price"):
        prices.setdefault(book, {})[norm(name)] = price
    upd = 0
    for rid, book, name, cur in con.execute(
            "SELECT rowid, 书, 名称, ifnull(基价,0) FROM quota_book").fetchall():
        if cur and cur > 0:
            continue
        p = prices.get(book, {}).get(norm(name))
        if p and p > 0:
            con.execute("UPDATE quota_book SET 基价=? WHERE rowid=?", (p, rid))
            upd += 1
    con.commit()
    # 3) 模糊兜底：同书内按相似度 ≥92 匹配未定价条目
    try:
        sys.path.insert(0, r"D:/dsh/计价软件/_pylibs2")
        from rapidfuzz import fuzz
    except Exception:
        fuzz = None
    if fuzz:
        by_book: dict[str, list[tuple[str, float]]] = {}
        for book, name, price in con.execute("SELECT 书,名称,基价 FROM quota_book_price"):
            by_book.setdefault(book, []).append((norm(name), price))
        fuzzy = 0
        for rid, book, name in con.execute(
                "SELECT rowid, 书, 名称 FROM quota_book WHERE ifnull(基价,0)=0").fetchall():
            key = norm(name)
            if len(key) < 4:
                continue
            best, bs = 0.0, 0
            for nm, price in by_book.get(book, []):
                sc = fuzz.token_set_ratio(key, nm)
                if sc > bs:
                    best, bs = price, sc
            if bs >= 92 and best > 0:
                con.execute("UPDATE quota_book SET 基价=? WHERE rowid=?", (best, rid))
                fuzzy += 1
        con.commit()
        print("模糊兜底补价", fuzzy, "条")
    total = con.execute("SELECT COUNT(*) FROM quota_book WHERE 基价>0").fetchone()[0]
    print("回填 %d 条；生产层有基价 %d" % (upd, total))
    for book, n in con.execute("SELECT 书,COUNT(*) FROM quota_book WHERE 基价>0 "
                               "GROUP BY 书 ORDER BY 2 DESC LIMIT 10"):
        print("  %-10s %d" % (book, n))
    con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
