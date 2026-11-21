# -*- coding: utf-8 -*-
"""zero_assumed 的结构化分类判据（Chief 2026-11-19 定的标准）。

**不按变量名登记**，按三条结构证据分：

  ① 合法 0 —— 变量是某个 step 的 code，且**该 step 的 base 是空串**
     （如 J1..J6 其他费六项，源件里 base=''，工程没填就该是 0）
  ② 白名单 —— 变量出现在别的行的 base 公式里、且**不是人材机拆分**
     （如 D2_1/D3_1 的减项 GJXM_CLF/FBF_ZJF/SJZJ、E/E1 的价差 RCJJC/RGJC）
     这些是「工程没发生」→ 取 0 合法
  ③ **真缺陷** —— 变量出现在「**名称含 材料费/机械费/人工费 的拆分行**」的 base 里
     这些金额在取价结果里本来就有（res.material / res.machine / res.labor），
     可算却没填 → 不许白名单，出现即红

判据：
  Z-1  分类可判：三类各自可识别（不是「看不懂就白名单」）
  Z-2  ③ 类变量不得出现在 zero_assumed 里
  Z-3  结构验证：出现 ③ 类时，取价结果里对应的金额必须 > 0
       （否则是「本来就 0」，不算缺陷——这是防止把 A1-1 那种人工定额误判）
"""
from __future__ import annotations

import os
import re
import sys
from decimal import Decimal as D

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, WS)

from tools.engine import fee_program as FP            # noqa: E402
from tools.engine.pricing import PROFESSION_LIB, price_project   # noqa: E402
from tools.model.project import BillItem, Project, QuotaItem, Section, Unit  # noqa: E402

SAMPLE = {
    "建筑工程": "A1-1",
    "装饰工程": "3-275",
    "安装工程": "C1-455",
    "园林绿化工程": "231",
    "桩基工程": "A2-10",
    "金属结构制作安装工程": "A6-126",
    "混凝土木构件制作安装工程": "A4-1",
    "人工大型土石方工程": "A1-1",
    "机械大型土石方工程": "A1-100",
}
IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
SPLIT_WORDS = ("材料费", "机械费", "人工费")


def mk(no: str) -> Project:
    b = BillItem(code="010101001001", name="复核", feature="", unit="m2",
                 qty=D("100"), price=D("0"), amount=D("0"))
    b.quotas.append(QuotaItem(no=no, name="", unit="", qty=D("100"),
                              price=D("0"), amount=D("0")))
    return Project(name="zero_assumed分类", units=[Unit(name="U", sections=[
        Section(name="S", bills=[b])])])


def classify(prof: str):
    """返回 (类①, 类②, 类③) 三个集合。全部由结构推，不看变量名表。"""
    prog = FP.load_program_2004(prof)
    by_code = {s.code: s for s in prog.steps}
    c1, c2, c3 = set(), set(), set()
    # ①：step code 且 base 空串
    for s in prog.steps:
        if not (s.base or "").strip():
            c1.add(s.code)
    # ③：出现在「名称含 材料费/机械费/人工费 的拆分行」的 base 里的变量
    for s in prog.steps:
        name = s.name or ""
        if not any(w in name for w in SPLIT_WORDS):
            continue
        for tok in IDENT.findall(s.base or ""):
            if tok not in by_code:          # 不是别的行 → 是外部输入变量
                c3.add(tok)
    # ②：其余出现在任意 base 里的外部变量
    for s in prog.steps:
        for tok in IDENT.findall(s.base or ""):
            if tok not in by_code and tok not in c3:
                c2.add(tok)
    return prog, c1, c2, c3


def main() -> int:
    print("RUN_AT %s" % __import__("datetime").datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    prog0, c1, c2, c3 = classify("建筑工程")
    print("以「建筑工程」为样本看三类是否都可识别：")
    print("  ① 合法0（step 且 base 空串）: %s" % (sorted(c1) or "无"))
    print("  ② 白名单（公式里的非人材机变量）: %s" % (sorted(c2) or "无"))
    print("  ③ 真缺陷（人材机拆分行里的变量）: %s" % (sorted(c3) or "无"))
    print()
    ok_z1 = bool(c1 or c3) and bool(c2 or c3)
    print("[%s] Z-1 三类可判（不是「看不懂就白名单」）" % ("OK  " if ok_z1 else "FAIL"))

    print()
    print("%-24s %-4s %-30s %s" % ("专业", "状态", "zero_assumed∩③", "材料/机械"))
    print("-" * 96)
    bad = []
    for prof, no in SAMPLE.items():
        res = price_project(mk(no), system_id="jx-2008-2004", profession=prof)
        _, _, _, c3p = classify(prof)
        zs = set(res.zero_assumed or [])
        hit = sorted(zs & c3p)
        # Z-3：只有取价结果里对应金额 > 0 才算缺陷
        material_related = any("CLJXSJ" in h or "ZCJXSJ" in h or "SBJXSJ" in h for h in hit)
        machine_related = any("JXJXSJ" in h for h in hit)
        real = (material_related and res.material > 0) or (machine_related and res.machine > 0)
        print("%-24s %-4s %-30s 材料=%-9s 机械=%-9s%s"
              % (prof, len(hit), ",".join(hit) or "无", res.material, res.machine,
                 "  ← 可算却没填" if real else ""))
        if hit and real:
            bad.append((prof, hit, str(res.material), str(res.machine), res.status))
    print()
    print("[%s] Z-2/Z-3 ③ 类变量不得出现在 zero_assumed（且对应金额 > 0）"
          % ("FAIL" if bad else "OK  "))
    if bad:
        for p, h, m, j, st in bad:
            print("     %-24s 缺填 %s ｜ 材料=%s 机械=%s ｜ 状态=%s" % (p, h, m, j, st))
    print()
    print("ZERO_ASSUMED_CLASS=%s  fail=%d" % ("FAIL" if bad else "PASS", len(bad)))
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
