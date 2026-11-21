# -*- coding: utf-8 -*-
"""跨库静默借价的**硬证据**（Chief 2026-11-19 派工）。

要回答的一件事：六专业 `check=0` 那批里，市政/园林那几行**实际命中的定额来自哪个库**。
做法不改产品代码：
  ① 直接调 `pricing._lookup_quota_with_fallback`（被测量对象本身），取 (row, 命中库)；
  ② 用我自己的 SQL 独立核「该编号在哪些库」——两路必须一致；
  ③ 反向对照：拿一个**只在 zs2005** 的编号给「建筑工程」组价，
     建筑专业把 zs2005 的那条借来用了 → 借价不只是理论。
"""
from __future__ import annotations

import os
import sqlite3
import sys
from decimal import Decimal as D

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, WS)

from tools.engine.pricing import (          # noqa: E402
    PROFESSION_LIB, _backfill_libs, _lookup_quota_with_fallback, price_project)
from tools.model.project import BillItem, Project, QuotaItem, Section, Unit  # noqa: E402

DB = os.path.join(WS, "out", "sjms_quota.sqlite")


def con_ro():
    c = sqlite3.connect("file:%s?mode=ro" % DB.replace("\\", "/"), uri=True)
    c.row_factory = sqlite3.Row
    return c


def libs_having(code: str) -> list:
    con = con_ro()
    try:
        return [r["库"] for r in con.execute(
            'select distinct 库 from quota where 编号=? order by 库', (code,))]
    finally:
        con.close()


def mk(code: str) -> Project:
    b = BillItem(code="010101001001", name="复核", feature="", unit="m2",
                 qty=D("100"), price=D("0"), amount=D("0"))
    b.quotas.append(QuotaItem(no=code, name="", unit="", qty=D("100"),
                              price=D("0"), amount=D("0")))
    return Project(name="跨库借价实证", units=[Unit(name="U", sections=[
        Section(name="S", bills=[b])])])


def main() -> int:
    print("RUN_AT %s" % __import__("datetime").datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    print("=" * 92)
    print("① A1-1 在哪些库（我自己的 SQL）:", libs_having("A1-1") or "无")
    print()
    print("② 六专业：映射库 → 实际命中库")
    print("%-12s %-8s %-10s %-10s %-9s %-10s %s"
          % ("专业", "映射库", "A1-1命中库", "mySQL", "跨库?", "fee.A1", "费用文件"))
    print("-" * 92)
    cross = []
    con = con_ro()
    try:
        for prof, lib in PROFESSION_LIB.items():
            row, hit = _lookup_quota_with_fallback(con, lib, "A1-1")
            res = price_project(mk("A1-1"), system_id="jx-2008-2004", profession=prof)
            is_cross = bool(hit) and hit != lib
            if is_cross:
                cross.append((prof, lib, hit, "A1-1"))
            print("%-12s %-8s %-10s %-10s %-9s %-10s %s"
                  % (prof, lib, hit or "未命中", ",".join(libs_having("A1-1")) or "-",
                     "★是" if is_cross else "否", res.fee.get("A1"), res.program_id))
    finally:
        con.close()
    print()
    print("③ 反向对照：挑一个**只在 zs2005** 的编号，让「建筑工程」组价")
    con = con_ro()
    try:
        only_zs = con.execute(
            "select 编号 from quota where 库='zs2005' and trim(coalesce(编号,''))<>'' "
            "and cast(基价 as real)>0 and 编号 not in "
            "(select 编号 from quota where 库<>'zs2005' and trim(coalesce(编号,''))<>'') "
            "limit 1").fetchone()
    finally:
        con.close()
    if only_zs is None:
        print("   找不到「只在 zs2005」的编号 → 未验")
        return 1
    code = only_zs["编号"]
    print("   选定编号 = %r ｜ 所在库 = %s" % (code, libs_having(code)))
    res = price_project(mk(code), system_id="jx-2008-2004", profession="建筑工程")
    a1 = res.fee.get("A1")
    print("   建筑工程（映射库 tj2005）组价 → fee.A1 = %s ｜ missing = %s"
          % (a1, res.missing or "无"))
    borrowed = (a1 is not None and a1 != D("0.00") and not res.missing)
    print("   ⇒ %s" % ("**借到了**：建筑专业静默使用了 zs2005 的定额，且不报缺项"
                      if borrowed else "未借（会被记 missing）"))
    print()
    print("=" * 92)
    print("汇总：六专业里跨库命中的 = %d 个 %s"
          % (len(cross), [c[0] for c in cross] or "无"))
    print("VERDICT=%s" % ("存在静默跨库借价" if (cross or borrowed) else "未发现跨库借价"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
