# -*- coding: utf-8 -*-
"""信息价内存缓存：一次加载、多次查询，供批量价差匹配使用。

背景：price_diff_table 每条材料都查一次 26 万行库，1000 子目要跑 20+ 分钟。
本模块把信息价按「名称」建内存索引，批量匹配降到秒级。
"""
from __future__ import annotations

import os
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(HERE)), "out"))
IPDB = os.path.join(ROOT, "信息价", "info_price.sqlite")

_CACHE: dict | None = None


def load(force: bool = False) -> dict:
    """返回 {name: [(unit, price, period, tax), …]}（同名保留多期，最新在前）。"""
    global _CACHE
    if _CACHE is not None and not force:
        return _CACHE
    out: dict = {}
    if not os.path.isfile(IPDB):
        _CACHE = out
        return out
    con = sqlite3.connect(f"file:{IPDB}?mode=ro", uri=True)
    try:
        rows = con.execute(
            "SELECT name, ifnull(unit,''), price, period, ifnull(tax,'') "
            "FROM info_price WHERE ifnull(usable,0)=1 AND price>0 "
            "ORDER BY period DESC").fetchall()
    finally:
        con.close()
    for nm, u, p, per, tx in rows:
        out.setdefault(nm, []).append((u, float(p), per, tx))
    _CACHE = out
    return out


def get(name: str, unit: str = "") -> dict | None:
    """按名称+单位取最新一条；单位不符时返回该名称的第一条（调用方自行判断）。"""
    idx = load()
    recs = idx.get(name)
    if not recs:
        return None
    for u, p, per, tx in recs:
        if not unit or not u or u == unit:
            return {"price": p, "period": per, "unit": u, "tax": tx, "matched_name": name}
    u, p, per, tx = recs[0]
    return {"price": p, "period": per, "unit": u, "tax": tx, "matched_name": name}


def names() -> list:
    return list(load().keys())


def stats() -> dict:
    idx = load()
    return {"材料名数": len(idx),
            "记录数": sum(len(v) for v in idx.values())}


def main() -> int:
    import time
    t = time.time()
    s = stats()
    print("加载信息价索引：%d 种材料 / %d 条记录，耗时 %.2fs"
          % (s["材料名数"], s["记录数"], time.time() - t))
    for nm in ("机油", "电焊条", "非泵送砼"):
        print("   %-10s → %s" % (nm, get(nm)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
