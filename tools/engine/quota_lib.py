# -*- coding: utf-8 -*-
"""真实定额库只读适配：out\\sjms_quota.sqlite 表 quota → 基价法消耗量。

为什么需要它：`calc_boq_poc.QUOTA` 只有 11 个样例码（DE01…），真实工程导入的定额码
（如 A6-29 钢梯子制作）一律 MISS。这里只做「只读查库 + 拆成人材机三行」的适配，
综合单价仍由 `calc_boq_poc.unit_price` 算（管理费/附加税/利润口径不复制第二份）。

库归属：out/sjms_quota.sqlite 由数据侧建库，引擎 mode=ro 只读。
"""
from __future__ import annotations

import os
import re
import sqlite3
import urllib.parse
from decimal import Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(os.path.dirname(HERE))
DB_PATH = os.path.join(WS, "out", "sjms_quota.sqlite")

_cache: dict[str, dict | None] = {}


def _open_ro(path):
    """只读打开：优先包路径导入；单独运行本模块时兜底把 tools/lib 挂上。

    不写裸 `from sqopen import ...`——WS 的 sys.path 只有 WS 与 WS\tools\engine，
    tools\lib 不在其中，任何经 cli.py 的调用都会 ModuleNotFoundError（2026-11-16 实测）。
    """
    try:
        from tools.lib.sqopen import open_ro
    except ModuleNotFoundError:
        import sys as _sys
        _lib = os.path.join(WS, "tools", "lib")
        if _lib not in _sys.path:
            _sys.path.insert(0, _lib)
        from sqopen import open_ro
    return open_ro(path)


def _db():
    if not os.path.exists(DB_PATH):
        return None
    return _open_ro(DB_PATH)


def lookup(code: str) -> dict | None:
    """按定额编号取一行（多库同编号取第一条，库名一并返回）。查不到返回 None。"""
    code = str(code or "").strip()
    if not code:
        return None
    if code in _cache:
        return _cache[code]
    con = _db()
    row = None
    if con is not None:
        try:
            r = con.execute(
                "select 库,编号,名称,单位,单位系数,基价,人工费,材料费,机械费,工作内容"
                " from quota where 编号=? order by 库 limit 1", (code,)).fetchone()
        finally:
            con.close()
        if r is not None:
            row = {"lib": r["库"], "code": r["编号"], "name": r["名称"], "unit": r["单位"],
                   "unit_factor": str(r["单位系数"] or 1), "base": str(r["基价"] or 0),
                   "labor": str(r["人工费"] or 0), "material": str(r["材料费"] or 0),
                   "machine": str(r["机械费"] or 0), "work": r["工作内容"] or ""}
        else:
            row = _lookup_book(con, code) or _lookup_std17(con, code)
    _cache[code] = row
    return row


_UNIT_PREFIX = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*")


def _unit_factor(unit: str) -> str:
    """'100m²'→100、'10m'→10、'm2'→1。2017 索引里的单位就是这种写法。"""
    m = _UNIT_PREFIX.match(unit or "")
    if not m:
        return "1"
    try:
        v = float(m.group(1))
        return str(int(v)) if v == int(v) else str(v)
    except ValueError:
        return "1"


def _lookup_book(_con, code: str) -> dict | None:
    """旧序列库/定额书条目：编号形如「市政2002-0001」，基价取 quota_book.基价。

    调用方传入的连接此时可能已关闭，这里自己开只读连接。
    """
    con = _db()
    if con is None:
        return None
    try:
        r = con.execute(
            "select 书,编号,名称,单位,基价 from quota_book where 编号=? and ifnull(基价,0)>0 "
            "order by 书 limit 1", (code,)).fetchone()
    except Exception:
        return None
    finally:
        con.close()
    if r is None:
        return None
    unit = (r["单位"] or "").strip()
    m = re.match(r"^((?:10|100|1000)?(?:m2|m3|m|㎡|m²|m³|km|t|kg|个|座|处|套|台|组|根|株|棵|只|条|块|樘|次|项|元))", unit)
    clean_unit = m.group(1) if m else unit
    return {"lib": r["书"], "code": r["编号"], "name": r["名称"], "unit": clean_unit,
            "unit_factor": _unit_factor(clean_unit), "base": str(r["基价"] or 0),
            "labor": "0", "material": "0", "machine": "0", "work": ""}


def _lookup_std17(_con, code: str) -> dict | None:
    """2004 库查不到时回落 2017 条目库（std17_item_v2，仅 A 级）。

    注意：调用方在进入本函数前已关闭连接，因此这里自己开一条只读连接。
    """
    con = _db()
    if con is None:
        return None
    try:
        r = con.execute(
            'SELECT "定额编号","名称","单位","基价","人工费","材料费","机械费",'
            '"trust" FROM std17_item_v2 WHERE "定额编号"=? LIMIT 1', (code,)).fetchone()
    except Exception:
        return None
    finally:
        con.close()
    if r is None or (r["trust"] if "trust" in r.keys() else "A") != "A":
        return None
    return {"lib": "std17-2017", "code": r["定额编号"], "name": r["名称"] or "",
            "unit": r["单位"] or "", "unit_factor": _unit_factor(r["单位"] or ""),
            "base": str(r["基价"] or 0), "labor": str(r["人工费"] or 0),
            "material": str(r["材料费"] or 0), "machine": str(r["机械费"] or 0), "work": ""}


def consumption(code: str):
    """定额编号 → (cons, checks)。cons 形状与 calc_boq_poc.apply_conversions 一致。

    单价按「定额单位系数」归一到 1 个清单单位：price = 该费用 / 单位系数。
    这样 unit_price(cons, regime) 得到的金额即「每清单单位综合单价」。
    """
    q = lookup(code)
    if q is None:
        return None, None
    f = Decimal(q["unit_factor"]) or Decimal("1")
    cons = []
    for kind, key in (("人工", "labor"), ("材料", "material"), ("机械", "machine")):
        price = (Decimal(q[key]) / f)
        cons.append({"kind": kind, "name": "%s·%s" % (q["name"], kind),
                     "qty": Decimal("1"), "orig_qty": Decimal("1"),
                     "price": price, "orig_price": price})
    checks = {"定额存在": "OK", "来源": ("std17_item_v2" if q["lib"] == "std17-2017" else "sjms_quota.quota"), "库": q["lib"],
              "定额名称": q["name"], "定额单位": q["unit"], "单位系数": str(f),
              "人材机合计": q["base"], "消耗量守恒": "N/A（基价法三行拆分）"}
    return cons, checks
