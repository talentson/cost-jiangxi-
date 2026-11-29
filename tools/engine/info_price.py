# -*- coding: utf-8 -*-
"""江西省材料信息价库（OCR 结果）接入层。

数据源：out/信息价/info_price.sqlite（53 期，2021-04 ~ 2026-10，27 万行）。
口径：只认 usable=1；price_scope 分 CITY_市本级 / COUNTY_县区 / PROVINCE_全省；
      UNKNOWN 与被隔离行不参与取价（与既有前端口径一致）。
"""
from __future__ import annotations

import os
import sqlite3

ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out"))
DB = os.path.join(ROOT, "信息价", "info_price.sqlite")


def _con() -> sqlite3.Connection:
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con


def available() -> bool:
    return os.path.isfile(DB)


def issues() -> dict:
    """期数与可靠性概览。"""
    con = _con()
    try:
        rows = [dict(r) for r in con.execute(
            "SELECT issue, year, month, rows, rows_verified, rows_unverified FROM info_issue "
            "ORDER BY year DESC, month DESC")]
        rel = {r["period"]: dict(r) for r in con.execute("SELECT * FROM info_price_reliability")}
        for r in rows:
            info = rel.get(r["issue"]) or {}
            r["unusable"] = info.get("unusable")
            r["unusable_pct"] = info.get("unusable_pct")
        usable = con.execute("SELECT COUNT(*) FROM info_price WHERE ifnull(usable,0)=1").fetchone()[0]
        meta = {r["key"]: r["value"] for r in con.execute("SELECT key, value FROM info_meta")}
    finally:
        con.close()
    return {"issues": rows, "usable_rows": usable, "meta": meta}


def search(name: str = "", spec: str = "", city: str = "", period: str = "",
           limit: int = 50) -> dict:
    """按名称/规格/城市/期数检索可用信息价。"""
    con = _con()
    sql = ("SELECT period, city, name, spec, unit, price, tax, page, src_pdf, price_scope "
           "FROM info_price WHERE ifnull(usable,0)=1")
    args: list = []
    if name:
        sql += " AND name LIKE ?"
        args.append("%" + name + "%")
    if spec:
        sql += " AND ifnull(spec,'') LIKE ?"
        args.append("%" + spec + "%")
    if city:
        sql += " AND city=?"
        args.append(city)
    if period:
        sql += " AND period=?"
        args.append(period)
    sql += " ORDER BY period DESC, city, name LIMIT ?"
    args.append(int(limit))
    try:
        rows = [dict(r) for r in con.execute(sql, args)]
        cities = [r[0] for r in con.execute(
            "SELECT city FROM info_price WHERE ifnull(usable,0)=1 GROUP BY city ORDER BY COUNT(*) DESC")]
        periods = [r[0] for r in con.execute(
            "SELECT DISTINCT period FROM info_price WHERE ifnull(usable,0)=1 ORDER BY period DESC")]
    finally:
        con.close()
    return {"items": rows, "cities": cities, "periods": periods}


def latest(name: str, spec: str = "", unit: str = "", city: str = "") -> dict | None:
    """取最新一期可用价（同城市优先，其次全省）。"""
    if not available():
        return None
    con = _con()
    try:
        def q(where_city: str | None):
            sql = ("SELECT period, city, name, spec, unit, price, tax, page, src_pdf "
                   "FROM info_price WHERE ifnull(usable,0)=1 AND name LIKE ?")
            args: list = ["%" + name + "%"]
            if spec:
                sql += " AND ifnull(spec,'') LIKE ?"
                args.append("%" + spec + "%")
            if unit:
                sql += " AND ifnull(unit,'')=?"
                args.append(unit)
            if where_city:
                sql += " AND city=?"
                args.append(where_city)
            sql += " ORDER BY period DESC LIMIT 1"
            return con.execute(sql, args).fetchone()

        row = q(city) if city else None
        if row is None:
            row = q("全省") or q(None)
        if row is None and name:
            # 名称里带规格时（"水泥 42.5"）退化为按名称前缀检索
            core = "".join(ch for ch in name if "\u4e00" <= ch <= "\u9fff")[:4]
            if core:
                row = con.execute(
                    "SELECT period, city, name, spec, unit, price, tax, page, src_pdf "
                    "FROM info_price WHERE ifnull(usable,0)=1 AND name LIKE ? "
                    "ORDER BY period DESC LIMIT 1", ("%" + core + "%",)).fetchone()
        return dict(row) if row else None
    finally:
        con.close()


def suggest_for_materials(items: list[dict], city: str = "", limit: int = 200) -> dict:
    """给工程人材机清单匹配信息价：同名/同单位优先，返回差异。"""
    out = []
    for it in items[:limit]:
        hit = latest(it.get("name", ""), it.get("spec", ""), it.get("unit", ""), city)
        if not hit:
            out.append({"name": it.get("name"), "unit": it.get("unit"),
                        "project_price": it.get("price"), "info_price": None, "note": "未匹配"})
            continue
        try:
            pj = float(it.get("price") or 0)
            ip = float(hit["price"] or 0)
            diff = round(ip - pj, 2)
            pct = round((diff / pj * 100), 1) if pj else None
        except (TypeError, ValueError):
            diff, pct = None, None
        out.append({"name": it.get("name"), "unit": it.get("unit"),
                    "project_price": it.get("price"), "info_price": hit["price"],
                    "period": hit["period"], "city": hit["city"], "page": hit["page"],
                    "diff": diff, "pct": pct, "note": "已匹配"})
    return {"items": out, "count": len(out),
            "matched": sum(1 for x in out if x["note"] == "已匹配")}
