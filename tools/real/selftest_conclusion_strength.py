# -*- coding: utf-8 -*-
"""G8 结论强度机检自测：既要证明它抓得到，也要证明它不冤枉人。

用法：python tools\\real\\selftest_conclusion_strength.py
退出码：0=全部通过；1=有断言失败。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import conclusion_strength as cs  # noqa: E402

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FAILS = []


def chk(name, got, want):
    ok = got == want
    print("  %-4s %-52s got=%s want=%s" % ("PASS" if ok else "FAIL", name, got, want))
    if not ok:
        FAILS.append(name)


GOOD = """# 说明
经核对，13 本表-04 总造价均等于税基×1.09×0.945。

本项存在差异，属待核实事项，需补合同依据后再判。

## 人工确认点
- 下浮率 0.945 的合同依据

## 边界声明
本说明不构成审计定性意见。
"""

BAD_MIX = """# 说明
该表总造价按 3.005% 出数属计算错误，少计 6,607,803.49 元，此项待核实，需补资料。

## 人工确认点
- 无

## 边界声明
本说明不构成审计定性意见。
"""

QUOTED = """# 说明
原文照录：

> 该表总造价行按 3.005% 出数属计算错误，少计 6,607,803.49 元，此项待核实。

以上为被审单位原话，我们不作定性。

## 人工确认点
- 待补

## 边界声明
本说明不构成审计定性意见。
"""

NO_TAIL = """# 说明
经核对，表-04 与表-08 合计一致，差 0.00。
"""


def main():
    print("=== Q1 正例：强断言 + 弱化同段 → 必须命中 ===")
    r = cs.check_text(BAD_MIX, "bad")
    chk("混用数", r["混用数"], 1)
    chk("通过", r["通过"], False)
    chk("强断言词", r["强度混用"][0]["强断言"] in ("计算错误", "属计算错误"), True)

    print("\n=== Q1 反例：强弱分属不同段落 → 不应命中 ===")
    r = cs.check_text(GOOD, "good")
    chk("混用数", r["混用数"], 0)
    chk("有确认点", r["有确认点"], True)
    chk("有边界声明", r["有边界声明"], True)
    chk("通过", r["通过"], True)

    print("\n=== Q1 反例：引用块里的原话不算作者断言 ===")
    r = cs.check_text(QUOTED, "quoted")
    chk("混用数", r["混用数"], 0)
    chk("通过", r["通过"], True)

    print("\n=== Q2/Q3 反例：没有确认点也没有边界 → 两条都要报 ===")
    r = cs.check_text(NO_TAIL, "bare")
    chk("有确认点", r["有确认点"], False)
    chk("有边界声明", r["有边界声明"], False)
    chk("flags 条数", len(cs.flags(r)), 2)

    print("\n=== Q4 正例：历史错误原句（纯强断言 + 金额、无证据、无弱化）→ 必须命中 ===")
    HIST = """# 说明
表-04 总造价行按 3.005% 出数属计算错误，少计 6,607,803.49 元。

## 人工确认点
- 无

## 边界声明
本说明不构成审计定性意见。
"""
    r = cs.check_text(HIST, "hist")
    chk("Q4 待复核数", r["待复核数"], 1)
    chk("Q4 通过", r["通过"], False)
    chk("Q4 词", r["强度待复核"][0]["强断言"] in ("计算错误", "属计算错误"), True)

    print("\n=== Q4 反例：强断言 + 金额但引了源表 → 不应命中 ===")
    OK4 = """# 说明
表-04「七 工程总造价」9,699,371.21 元 = 表-04 税基 9,416,408.15 × 1.09 × 0.945（源：合盛路.xlsx!表-04!20）。

## 人工确认点
- 无

## 边界声明
本说明不构成审计定性意见。
"""
    r = cs.check_text(OK4, "ok4")
    chk("Q4 待复核数", r["待复核数"], 0)

    print("\n=== 真实件：交付包里的过程稿必须不通过 ===")
    p = os.path.join(WS, "out", "交付", "2026-11-10_白改黑审核书计价格式缺陷",
                     "审核书计价格式缺陷说明_白改黑_定稿_20261110.md")
    if os.path.isfile(p):
        r = cs.check_file(p)
        print("      段落=%d 混用=%d 有确认点=%s 有边界=%s" % (
            r["段落数"], r["混用数"], r["有确认点"], r["有边界声明"]))
        chk("过程稿被判不通过", r["通过"], False)
    else:
        print("      跳过：%s 不存在" % p)

    print("\n=== 真实件：更正说明（正本）应当通过 ===")
    p2 = os.path.join(WS, "out", "交付", "2026-11-10_白改黑审核书计价格式缺陷",
                      "更正说明_下浮系数0945_20261110.md")
    if os.path.isfile(p2):
        r = cs.check_file(p2)
        print("      段落=%d 混用=%d 有确认点=%s 有边界=%s" % (
            r["段落数"], r["混用数"], r["有确认点"], r["有边界声明"]))
        chk("更正说明无强度混用（引号内引用不算）", r["混用数"], 0)
        chk("更正说明无强断言未附证据", r["待复核数"], 0)
    else:
        print("      跳过：%s 不存在" % p2)

    print("\nRESULT=%s 失败%d项" % ("PASS" if not FAILS else "FAIL", len(FAILS)))
    for f in FAILS:
        print("  - %s" % f)
    return 0 if not FAILS else 1


if __name__ == "__main__":
    raise SystemExit(main())
