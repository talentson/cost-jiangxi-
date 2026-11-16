# -*- coding: utf-8 -*-
"""P0 修复一：summarize 必须显式要 O/B，禁止回落 PoC 常量；返回前断言 Σ组成行 == total。"""
p = r'tools\engine\calc_boq_poc.py'
s = open(p, encoding='utf-8-sig').read()

old_head = '''def summarize(regime, A, A1, A1_adj, A2):
    r = R[regime]
    other = [(n, money(v)) for n, v in OTHER_ITEMS]
    O = money(sum((v for _, v in other), D(0)))
    zy_tax = dict(other)["专业工程暂估价"]
    if regime.startswith("2013"):
        B = money(MEASURE_2013["单价措施费"])
        B1 = money(MEASURE_2013["单价措施人工"])'''
new_head = '''def _assert_rows_sum(total, rows):
    """Σ(组成行) 必须等于 total。加不出来的 total 一律拒绝（2026-11-16 事故后立）。"""
    body = sum((D(v) for _c, n, v in rows if "总造价" not in str(n)), D(0))
    if money(body) != money(total):
        raise ValueError("Σ组成行 %s ≠ 总造价 %s：rows 与 total 不自洽，拒绝写库"
                         % (money(body), money(total)))


def summarize(regime, A, A1, A1_adj, A2, O=None, B=None, other=None, sources=None):
    """汇总取费。

    **O（其他项目费）/ B（单价措施费）必须由调用方给出**：工程无源就传 0 并在 sources 里写
    「无源」，本函数**不得**引用 OTHER_ITEMS / MEASURE_2013 —— 那两个是 PoC 演示常量，
    2026-11-16 曾把 20,000+15,000+3,000+1,200+800=42,000 与 2,000 编进真实工程的 total。
    返回前断言 Σ组成行 == total。
    """
    if O is None or B is None:
        raise ValueError("summarize 必须显式给 O/B（其他项目费/单价措施费）；"
                         "无源请传 0 并置 sources['x']='无源'，不得回落 PoC 常量")
    r = R[regime]
    other = [(n, money(v)) for n, v in (other or [])]
    O = money(O)
    B = money(B)
    zy_tax = money(dict(other).get("专业工程暂估价", 0))
    缺源 = [k for k, v in (sources or {}).items() if v == "无源"]
    if not other and "其他项目" not in 缺源:
        缺源.append("其他项目明细（无源 → 0）")
    if regime.startswith("2013"):
        B1 = money((sources or {}).get("单价措施人工额", 0))'''
assert old_head in s
s = s.replace(old_head, new_head, 1)

old_2013 = '''        return {"rows": rows, "total": M, "A": A, "B": B, "C": C, "O": O, "I": I,
                "K": K, "other": other}'''
new_2013 = '''        _assert_rows_sum(M, rows)
        return {"rows": rows, "total": M, "A": A, "B": B, "C": C, "O": O, "I": I,
                "K": K, "other": other, "缺源": 缺源,
                "rows_sum": str(sum((D(v) for _c, n, v in rows if "总造价" not in n), D(0)))}'''
assert old_2013 in s
s = s.replace(old_2013, new_2013, 1)

old_2024 = '''    return {"rows": rows, "total": total, "A": A, "M": M2, "O": O, "V": V,
            "m1": m1, "m2": m2, "m3": m3, "m4": m4, "taxable": taxable, "other": other}'''
new_2024 = '''    _assert_rows_sum(total, rows)
    return {"rows": rows, "total": total, "A": A, "M": M2, "O": O, "V": V,
            "m1": m1, "m2": m2, "m3": m3, "m4": m4, "taxable": taxable, "other": other,
            "缺源": 缺源,
            "rows_sum": str(sum((D(v) for _c, n, v in rows if "总造价" not in str(n)), D(0)))}'''
assert old_2024 in s
s = s.replace(old_2024, new_2024, 1)

# 常量加警示注释（保留导出名，避免其他域 import 立刻报错；但本模块生产链路已不再引用）
s = s.replace('''OTHER_ITEMS = [("暂列金额", "20000"), ("专业工程暂估价", "15000"),''',
'''# ⚠ PoC 演示常量（2026-11-16）：**生产链路禁止引用**。summarize() 已改为必须显式传 O/B，
# 引用本常量的调用方等于把编造金额写进真实工程。仅 __main__ 演示与历史对照可用。
OTHER_ITEMS = [("暂列金额", "20000"), ("专业工程暂估价", "15000"),''', 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('summarize 已改：必须显式 O/B + Σ行断言；常量加禁用警示')
