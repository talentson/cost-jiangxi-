# -*- coding: utf-8 -*-
"""真实定额库只读适配：out\\sjms_quota.sqlite 表 quota → 基价法消耗量。

为什么需要它：`calc_boq_poc.QUOTA` 只有 11 个样例码（DE01…），真实工程导入的定额码
（如 A6-29 钢梯子制作）一律 MISS。这里只做「只读查库 + 拆成人材机三行」的适配，
综合单价仍由 `calc_boq_poc.unit_price` 算（管理费/附加税/利润口径不复制第二份）。

库归属：out/sjms_quota.sqlite 由数据侧建库，引擎 mode=ro 只读。
"""
from __future__ import annotations

import os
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
    _cache[code] = row
    return row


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
    checks = {"定额存在": "OK", "来源": "sjms_quota.quota", "库": q["lib"],
              "定额名称": q["name"], "定额单位": q["unit"], "单位系数": str(f),
              "人材机合计": q["base"], "消耗量守恒": "N/A（基价法三行拆分）"}
    return cons, checks
