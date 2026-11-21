# -*- coding: utf-8 -*-
"""决定性证据：市政/园林专业的 total 值是对的（按原文公式可复算），而 check() 的式子不对。

做法：
 ① 从 2004 费用文件原文取总行 BaseAmount，用它**自己**的公式复算一遍，
    与 PriceResult.total() 比 → 相等即「值对」；
 ② 再与 check() 的隐含值 Σ(A..J)−K+L 比 → 不等即「判据错」；
 ③ 实跑 CLI：看这 3 个专业 rc / 是否落表 / stderr 给的原因。
"""
from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
from decimal import Decimal as D

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, WS)

from tools.engine import fee_program as FP          # noqa: E402
from tools.engine.pricing import price_project      # noqa: E402
from tools.model.project import BillItem, Project, QuotaItem, Section, Unit  # noqa: E402
from tools.pricing_cli import project_to_dict       # noqa: E402

PY = r"D:\工作\audit\.venv\Scripts\python.exe"
QA = os.path.join(WS, "out", "qa")
PROFS = [("建筑工程", "tj2005", "A1-1"), ("装饰工程", "zs2005", "A1-1"),
         ("安装工程", "az2005", "A1-1"), ("市政建筑工程", "sz2006", "A1-1"),
         ("市政安装工程", "sz2006", "A1-1"), ("园林绿化工程", "yl2006", "A1-1")]


def probe_quota(lib: str) -> str | None:
    con = sqlite3.connect("file:%s?mode=ro" % os.path.join(WS, "out", "sjms_quota.sqlite")
                          .replace("\\", "/"), uri=True)
    try:
        r = con.execute('select 编号 from quota where 库=? and CAST(基价 AS REAL)>0 limit 1',
                        (lib,)).fetchone()
    finally:
        con.close()
    return r[0] if r else None


def mk(no: str) -> Project:
    b = BillItem(code="010101001001", name="复核", feature="", unit="m2",
                 qty=D("100"), price=D("0"), amount=D("0"))
    b.quotas.append(QuotaItem(no=no, name="", unit="", qty=D("100"),
                              price=D("0"), amount=D("0")))
    return Project(name="市政园林恒等式", units=[Unit(name="U", sections=[
        Section(name="S", bills=[b])])])


print("=" * 92)
print("① 值对不对：按费用文件原文公式复算 total  vs  引擎 total  vs  check() 隐含值")
print("=" * 92)
rows_cache = FP._rows_2004()
for prof, lib, _ in PROFS:
    no = probe_quota(lib)
    if not no:
        print("%-12s 库 %s 无可组价定额 → 未验" % (prof, lib))
        continue
    res = price_project(mk(no), system_id="jx-2008-2004", profession=prof)
    prog = FP.load_program_2004(prof)
    total_step = [s for s in prog.steps if s.code == prog.total_key][0]
    # 原文公式复算（用引擎已算出的各分项，纯粹重放原文那条式子）
    try:
        replayed = FP._Expr(total_step.base,
                            lambda n: res.fee.get(n, D(0)),
                            set()).run()
    except Exception as exc:
        replayed = "式子里用了 fee 之外的变量：%s" % exc
    check_implied = res.total() - res.check()
    print("%-12s 定额=%-8s 总键=%-2s" % (prof, no, prog.total_key))
    print("             原文公式 = %s" % total_step.base)
    print("             引擎 total = %-16s 原文公式重放 = %-16s  差值 = %s"
          % (res.total(), replayed, (res.total() - replayed)
             if isinstance(replayed, D) else "—"))
    print("             check() 隐含值 = %-16s check = %s  → %s"
          % (check_implied, res.check(),
             "值对、判据错（原文公式≠代码恒等式）" if isinstance(replayed, D)
             and res.total() == replayed and res.check() != D("0") else "需人判"))
    print("             status = %s  未取到费项 = %s" % (res.status, res.missing_items))

print()
print("=" * 92)
print("② 实跑 CLI：这 3 个专业现在还能不能出表")
print("=" * 92)
os.makedirs(QA, exist_ok=True)
env = dict(os.environ, PYTHONUTF8="1")
for prof, lib, _ in PROFS:
    no = probe_quota(lib)
    if not no:
        continue
    p = mk(no)
    p.system_id = "jx-2008-2004"
    jp = os.path.join(QA, "_ident_%s.json" % prof)
    with open(jp, "w", encoding="utf-8") as f:
        json.dump(project_to_dict(p), f, ensure_ascii=False, indent=2)
    out_x = os.path.join(QA, "_ident_%s.xlsx" % prof)
    if os.path.exists(out_x):
        os.remove(out_x)
    cp = subprocess.run([PY, os.path.join(WS, "tools", "pricing_cli.py"), "price", jp,
                         "--system", "jx-2008-2004", "--profession", prof, "--out", out_x],
                        capture_output=True, text=True, encoding="utf-8", env=env, cwd=WS)
    err = [l for l in (cp.stderr or "").strip().splitlines() if l.strip()]
    print("%-12s rc=%-2s 落表=%-5s 原因=%s"
          % (prof, cp.returncode, os.path.exists(out_x), err[:2] or "无"))
