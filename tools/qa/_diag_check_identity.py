# -*- coding: utf-8 -*-
"""诊断二：① 缺定额价落表的抬头是否如实；② check() 的 2008 恒等式是否只对建筑/装饰成立。

背景：2004 各费用文件的「造价行」公式**按专业不同**：
  建筑/装饰   M = A+B+C+D+E+F+G+H+I+J - K + L
  市政/园林   L = A+B+C+D+E+F+G+H+I - J + K
  轨交        K = A+B+C+D+E+F+G - I + J
  园林养护    K = A+B+C+D+E+F+G+H+I+J
而 pricing.PriceResult.check() 对 2008 一律用 Σ(A..J) − K + L。
若该式只对建筑/装饰成立，则其他专业的**正确**结果会被判「恒等式不闭合」
→ 新加的 artifact_forbidden 会据此**拒出表**，并给出一个假原因。
"""
from __future__ import annotations

import os
import sys
from decimal import Decimal as D

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, WS)

from tools.engine import fee_program as FP          # noqa: E402
from tools.engine.pricing import price_project      # noqa: E402
from tools.model.project import BillItem, Project, QuotaItem, Section, Unit  # noqa: E402


def proj(no: str, qty: str = "100") -> Project:
    b = BillItem(code="010101001001", name="平整场地", feature="", unit="m2",
                 qty=D(qty), price=D("0"), amount=D("0"))
    b.quotas.append(QuotaItem(no=no, name="", unit="", qty=D(qty),
                              price=D("0"), amount=D("0")))
    return Project(name="恒等式诊断", units=[Unit(name="U", sections=[
        Section(name="S", bills=[b])])])


print("=" * 78)
print("① 各专业：费用文件总行公式  vs  check() 用的恒等式")
print("=" * 78)
professions = ["建筑工程", "装饰工程", "安装工程", "市政建筑工程", "市政安装工程", "园林绿化工程"]
for prof in professions:
    try:
        prog = FP.load_program_2004(prof)
    except Exception as exc:
        print("%-12s 取费程序取不到：%s" % (prof, exc))
        continue
    tk = [s for s in prog.steps if s.code == prog.total_key]
    formula = tk[0].base if tk else "?"
    res = price_project(proj("A1-1"), system_id="jx-2008-2004", profession=prof)
    print("%-12s 文件=%-46s 总键=%-2s check=%-12s status=%s"
          % (prof, prog.file_key.rsplit("__", 1)[-1], prog.total_key,
             res.check(), res.status))
    print("             文件原文公式：%s" % formula)
    print("             check 用的式子：Σ(A..J) - K + L   ← 与原文不同则为假红")

print()
print("=" * 78)
print("② 逐个费用文件：原文公式 == 代码恒等式 的占比")
print("=" * 78)
rows = FP._rows_2004()
family = sorted({FP._clean(r["__file"]) for r in rows
                 if FP._clean(r["__file"]).startswith("定额计价工料法__费用文件__")})
same, diff, nosum = [], [], []
for fk in family:
    prog_rows = [r for r in rows if FP._clean(r["__file"]) == fk
                 and FP._clean(r["__table"]) == "Summary"]
    if not prog_rows:
        nosum.append(fk)
        continue
    hit = [r for r in prog_rows if any(w in FP._clean(r["Description"])
                                       for w in FP.TOTAL_WORDS_2004)]
    if not hit:
        nosum.append(fk)
        continue
    f = hit[-1]
    base = FP._clean(f["BaseAmount"]).replace(" ", "")
    if base == "A+B+C+D+E+F+G+H+I+J-K+L":
        same.append(fk)
    else:
        diff.append((fk.rsplit("__", 1)[-1], FP._clean(f["CostCode"]), base))
print("与代码恒等式相同（Σ(A..J)−K+L）：%d 个" % len(same))
print("不同的：%d 个" % len(diff))
for name, code, base in diff:
    print("   %-40s 总键=%-2s 原文=%s" % (name, code, base))
print("无 Summary/造价行：%d 个" % len(nosum))
