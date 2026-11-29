# -*- coding: utf-8 -*-
"""台班参考价：把 OCR 出的机械/仪表台班条目与本地材料价库里的机械租赁价对照。

口径：台班定额本身在旧序列库里没有基价（书上有，库内为 0），这里只给
「可匹配到的租赁参考价」，明确标为参考，不进计价合计。
"""
from __future__ import annotations

import os
import sqlite3

ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out"))
DB = os.path.join(ROOT, "sjms_quota.sqlite")


def _con() -> sqlite3.Connection:
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con


def search(q: str = "", limit: int = 50) -> dict:
    """台班条目 + 材料价库可匹配的参考价（fuzzy 名称前缀）。"""
    import sys as _sys
    _sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__)))), "_pylibs2"))
    from rapidfuzz import fuzz
    con = _con()
    sql = "SELECT 书, 编号, 名称, 单位, 基价 FROM quota_book WHERE 书 IN ('机械台班','仪表台班')"
    args: list = []
    if q:
        sql += " AND 名称 LIKE ?"
        args.append("%" + q + "%")
    sql += " ORDER BY 书, 名称 LIMIT ?"
    args.append(int(limit))
    try:
        rows = [dict(r) for r in con.execute(sql, args)]
        prices = []
        for r in con.execute("SELECT 名称, 价格, 单位, 库 FROM material_price "
                             "WHERE ifnull(单位,'')='台班'"):
            try:
                v = float(str(r["价格"]).strip() or 0)
            except ValueError:
                continue
            if v > 0:
                prices.append((r["名称"], v, r["单位"], r["库"]))
    finally:
        con.close()
    import re as _re

    def norm(t: str) -> str:
        """只留中文与数字/小数点，去掉 C{1-54} 这类编号前缀与标点。"""
        t = _re.sub(r"^[A-Z]\{[^}]*\}", "", t or "")
        t = _re.sub(r"(?i)(m3|m2|m\b|台班|kg|吨|t\b)", " ", t)   # 单位不参与比对
        return _re.sub(r"[^\u4e00-\u9fff0-9.]", "", t)

    def nums(t: str) -> set[str]:
        return set(_re.findall(r"\d+(?:\.\d+)?", t or ""))

    for r in rows:
        best, score = None, 0
        rn = norm(r["名称"])
        rnum = nums(rn)
        for nm, price, unit, lib in prices:
            pn = norm(nm)
            sc = max(fuzz.token_set_ratio(rn, pn), fuzz.partial_ratio(rn, pn))
            # 规格数字必须对得上（0.6 ≠ 1.6），否则降分
            if rnum and not (rnum & nums(pn)):
                sc -= 25
            if sc > score:
                best, score = (nm, price, unit, lib), sc
        if best and score >= 72:
            r["ref_price"] = best[1]
            r["ref_name"] = best[0]
            r["ref_unit"] = best[2]
            r["ref_lib"] = best[3]
            r["match"] = score
        else:
            r["ref_price"] = None
            r["match"] = score or 0
    matched = sum(1 for r in rows if r.get("ref_price") is not None)
    return {"items": rows, "count": len(rows), "matched": matched,
            "note": "台班定额本身无基价；ref_price 为材料价库可匹配的租赁参考价，不进合计"}
