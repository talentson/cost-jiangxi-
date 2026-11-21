# -*- coding: utf-8 -*-
"""表-09 风险费单价增量判据（Chief 2026-11-19 定法，不依赖渲染）。

模板层已确认（`_tmp\\rpt_xml\\表-09_含风险.xml`，本节由脚本现取，不手抄）：
  c9  = [所有清单措施.MaterialRiskAmount] / IIF([所有清单措施.Quantity]=0,1,[所有清单措施.Quantity])
  c10 = [所有清单措施.MachineRiskAmount]  / IIF([所有清单措施.Quantity]=0,1,[所有清单措施.Quantity])

⇒ 单价增量 = 风险额 ÷ IIF(量=0, 1, 量)

为什么要这条：真实件（nas）48/48 的「风险费用」行**数值全空**，
两份表-09 单价相等是 `0.00 == 0.00` 的**退化复绿**，证明不了「风险额非 0 时怎么进单价」。
这条判据不靠渲染，用造数据直接验公式。

三条判据：
  R1  模板公式原文与我理解的一致（从 XML 现取，防手抄错）
  R2  参考实现在边界上正确：R=1000/Q=100 → 10.00 ｜ Q=0 → 1000.00（不除零）｜ R=0 → 0
  R3  与**产品实现**比对：产品若无实现 → `UNVER`（**不判 PASS**）；
      有实现则逐例比，错法（R×Q、R/Q 未兜底、漏算）必须红

退出码：0 全过；1 有 FAIL；2 UNVER（产品无实现，判不了）
"""
from __future__ import annotations

import io
import os
import re
import sys
from decimal import Decimal as D

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
XML = os.path.join(WS, "_tmp", "rpt_xml", "表-09_含风险.xml")
Q2 = D("0.01")


def q2(x) -> D:
    return D(x).quantize(Q2)


# ---------------------------------------------------------------- R1 取模板原文
def template_formulas() -> list:
    if not os.path.exists(XML):
        return []
    s = io.open(XML, encoding="utf-8").read()
    pat = re.compile(r"\[所有清单措施\.(MaterialRiskAmount|MachineRiskAmount)\]\s*/\s*"
                     r"IIF\(\[所有清单措施\.Quantity\]=0,\s*1,\s*"
                     r"\[所有清单措施\.Quantity\]\)")
    return sorted({m.group(0) for m in pat.finditer(s)})


# ---------------------------------------------------------------- R2 参考实现
def risk_unit_increment(risk_amount, quantity) -> D:
    """单价增量 = 风险额 ÷ IIF(量=0, 1, 量)。模板公式的直译。"""
    r = D(str(risk_amount))
    q = D(str(quantity))
    denom = q if q != 0 else D("1")
    return q2(r / denom)


# ---------------------------------------------------------------- R3 产品实现
def find_product_impl():
    """在产品代码里找风险费的计算实现（不是模板文本检查）。

    排除 tools/qa（我自己）与 tools/reports/chk_t09_rpt_templates.py（那是模板文本判据）。
    """
    hits = []
    for top in ("tools/engine", "tools/model", "tools/interface", "tools/import_"):
        root = os.path.join(WS, *top.split("/"))
        for dp, dn, fn in os.walk(root):
            dn[:] = [d for d in dn if d != "__pycache__"]
            for f in fn:
                if not f.endswith(".py"):
                    continue
                p = os.path.join(dp, f)
                try:
                    s = io.open(p, encoding="utf-8", errors="replace").read()
                except OSError:
                    continue
                if re.search(r"MaterialRiskAmount|MachineRiskAmount|risk_amount|风险费", s):
                    hits.append(os.path.relpath(p, WS))
    return hits


def main() -> int:
    print("RUN_AT %s" % __import__("datetime").datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    fails, unver = 0, 0
    print("=" * 88)

    # R1
    fs = template_formulas()
    print("R1 模板公式原文（从 XML 现取，%d 条去重后）:" % len(fs))
    for f in fs:
        print("   ", f)
    r1 = len(fs) == 2 and any("MaterialRisk" in f for f in fs) and any("MachineRisk" in f for f in fs)
    print("[%s] R1 两条公式都取到且含除零兜底" % ("OK  " if r1 else "FAIL"))
    fails += 0 if r1 else 1

    # R2
    print()
    print("R2 参考实现（模板公式直译）:")
    cases = [(1000, 100, D("10.00"), "R=1000 Q=100"),
             (1000, 0, D("1000.00"), "R=1000 Q=0（除零兜底）"),
             (0, 100, D("0.00"), "R=0   Q=100"),
             (1000, 7, D("142.86"), "R=1000 Q=7（非整除）")]
    r2 = True
    for r, q, want, label in cases:
        got = risk_unit_increment(r, q)
        ok = got == want
        r2 &= ok
        print("   [%s] %-24s → %-10s 期望 %-10s" % ("OK  " if ok else "FAIL", label, got, want))
    fails += 0 if r2 else 1

    # R2b 错法必须红（证明这条判据能抓错，不是只会算对）
    print()
    print("R2b 三种错法必须被判红（用同一套判据去判假实现）:")

    def judge(impl) -> bool:
        """impl(R,Q) -> Decimal；对四种情形逐条比，全过才算对。"""
        for r, q, want, _ in cases:
            try:
                if impl(r, q) != want:
                    return False
            except Exception:
                return False
        return True

    wrongs = [
        ("把风险额×量（R×Q）", lambda r, q: q2(D(str(r)) * D(str(q)))),
        ("不除量直接当增量（R）", lambda r, q: q2(D(str(r)))),
        ("除零不兜底（Q=0 抛异常）",
         lambda r, q: q2(D(str(r)) / D(str(q)))),
    ]
    r2b = True
    for name, fn in wrongs:
        judged_red = (judge(fn) is False)      # 错法必须被判不通过
        r2b &= judged_red
        print("   [%s] %-28s → 判红=%s" % ("OK  " if judged_red else "FAIL", name, judged_red))
    ok_good = judge(risk_unit_increment)
    print("   [%s] %-28s → 判绿=%s" % ("OK  " if ok_good else "FAIL", "正确实现（对照组）", ok_good))
    r2b &= ok_good
    fails += 0 if r2b else 1

    # R3
    print()
    impl = find_product_impl()
    print("R3 产品实现探测（tools/engine|model|interface|import_ 下，排除模板文本判据）:")
    if not impl:
        print("   **0 命中 → 我们没有风险费的计算实现**")
        print("[UNVER] R3 无产品实现可比 → 本条判据当前**判不了**，不得判 PASS")
        unver += 1
    else:
        print("   命中 %d 个文件：%s" % (len(impl), impl[:5]))
        print("   （需人工确认哪个是计算实现，再逐例比对；本脚本不臆测）")
        unver += 1

    print()
    print("=" * 88)
    verdict = "FAIL" if fails else ("UNVER" if unver else "PASS")
    print("T09_RISK_FORMULA=%s  fail=%d unver=%d" % (verdict, fails, unver))
    print()
    print("说明（写进结论，不许省）：")
    print("  · R2 证明的是「按模板公式直译应该得什么」，不是「产品算对了」；")
    print("  · 真实件 48/48 风险额为 0，两份单价相等是 0.00==0.00 的退化复绿；")
    print("  · 在 R3 拿到产品实现之前，`风险费进不进综合单价` 一律记「无实现·无证据」。")
    return 1 if fails else (2 if unver else 0)


if __name__ == "__main__":
    raise SystemExit(main())
