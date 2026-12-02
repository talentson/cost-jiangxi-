# -*- coding: utf-8 -*-
"""人工补价：把询价结果写入 material_price_manual，价差计算优先取此表。

表结构：material_price_manual(材料, 单位, 含税价, 税率%, 来源, 询价日期)
读取优先级：人工补价 > 信息价 > 无（待询价）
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
DB = os.path.join(ROOT, "sjms_quota.sqlite")


def ensure_table(db: str = DB) -> None:
    con = sqlite3.connect(db)
    con.execute("""CREATE TABLE IF NOT EXISTS material_price_manual(
        材料 TEXT, 单位 TEXT, 含税价 REAL, 税率 REAL, 来源 TEXT, 询价日期 TEXT,
        PRIMARY KEY (材料, 单位))""")
    con.commit()
    con.close()


def upsert(items: list, db: str = DB) -> int:
    """items = [{"材料","单位","含税价","税率","来源","询价日期"}]"""
    ensure_table(db)
    con = sqlite3.connect(db)
    n = 0
    for it in items or []:
        con.execute(
            "INSERT OR REPLACE INTO material_price_manual VALUES (?,?,?,?,?,?)",
            (it.get("材料", ""), it.get("单位", ""), float(it.get("含税价") or 0),
             float(it.get("税率") or 12.75), it.get("来源") or "人工询价",
             it.get("询价日期") or ""))
        n += 1
    con.commit()
    con.close()
    return n


def lookup(name: str, unit: str, db: str = DB) -> dict | None:
    if not os.path.isfile(db):
        return None
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        row = con.execute(
            "SELECT 含税价, 税率, 来源, 询价日期 FROM material_price_manual "
            "WHERE 材料=? AND 单位=?", (name, unit)).fetchone()
    except sqlite3.OperationalError:
        row = None
    finally:
        con.close()
    if not row:
        return None
    return {"price": float(row[0]), "tax": "%.2f" % float(row[1]), "period": row[3] or "",
            "unit": unit, "matched_name": name, "by": row[2] or "人工询价"}


def stats(db: str = DB) -> dict:
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        n = con.execute("SELECT COUNT(*) FROM material_price_manual").fetchone()[0]
    except sqlite3.OperationalError:
        n = 0
    finally:
        con.close()
    return {"已补价材料": n}


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--add", nargs=0, help="从标准输入读 JSON 追加")
    ap.add_argument("--stats", action="store_true")
    a = ap.parse_args()
    if a.stats:
        print(stats())
        return 0
    print("用法：manual_price.upsert([{...}]) / --stats 查看已补数量")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
