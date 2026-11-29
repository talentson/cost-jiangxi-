# -*- coding: utf-8 -*-
"""操作留痕：定额采用/手录/删除等写操作统一记到 out/_audit_log.db。

用途：审计可追溯——谁在什么时候、给哪条清单、写入了哪条定额、基价多少、来源何处。
"""
from __future__ import annotations

import datetime
import os
import sqlite3

ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "out"))
DB = os.path.join(ROOT, "_audit_log.db")


def _con() -> sqlite3.Connection:
    con = sqlite3.connect(DB)
    con.execute("""CREATE TABLE IF NOT EXISTS op_log(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        ts TEXT, pid TEXT, action TEXT, code TEXT, quota TEXT,
        name TEXT, price REAL, source TEXT, operator TEXT)""")
    return con


def write(pid: str, action: str, code: str = "", quota: str = "", name: str = "",
          price: float | str = 0, source: str = "", operator: str = "web") -> None:
    con = _con()
    try:
        con.execute("INSERT INTO op_log(ts, pid, action, code, quota, name, price, source, operator)"
                    " VALUES (?,?,?,?,?,?,?,?,?)",
                    (datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), pid, action, code,
                     quota, name, float(price or 0), source, operator))
        con.commit()
    finally:
        con.close()


def read(pid: str = "", limit: int = 100) -> list[dict]:
    con = _con()
    con.row_factory = sqlite3.Row
    try:
        sql = "SELECT * FROM op_log"
        args: list = []
        if pid:
            sql += " WHERE pid=?"
            args.append(pid)
        sql += " ORDER BY id DESC LIMIT ?"
        args.append(int(limit))
        return [dict(r) for r in con.execute(sql, args)]
    finally:
        con.close()
