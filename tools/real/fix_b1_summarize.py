# -*- coding: utf-8 -*-
"""修 B1 通道：sources 只装语义（有源/无源），B1 走独立入参；B1 缺 → C/I/K/M 一律 None。"""
p = r'tools\engine\calc_boq_poc.py'
s = open(p, encoding='utf-8-sig').read()

# ① 签名加 B1
s = s.replace("def summarize(regime, A, A1, A1_adj, A2, O=None, B=None, other=None, sources=None):",
              "def summarize(regime, A, A1, A1_adj, A2, O=None, B=None, other=None, sources=None, B1=None):", 1)

# ② 2013 分支：B1 缺则 C/I/K/M 全 None
old = '''    缺源 = [k for k, v in (sources or {}).items() if v == "无源"]
    if not other and "其他项目" not in 缺源:
        缺源.append("其他项目明细（无源 → 0）")
    if regime.startswith("2013"):
        B1 = money((sources or {}).get("单价措施人工额", 0))'''
new = '''    # sources 的 value 只许是「有源 / 无源」——数值一律走参数（2026-11-16 硬约束）。
    bad = [k for k, v in (sources or {}).items() if v not in ("有源", "无源")]
    if bad:
        raise ValueError("sources 只许装语义值（有源/无源），检到数值通道：%s" % bad)
    缺源 = [k for k, v in (sources or {}).items() if v == "无源"]
    if not other and "其他项目" not in 缺源:
        缺源.append("其他项目明细（无源 → 0）")
    if regime.startswith("2013"):
        if B1 is None:
            # 「单价措施人工费」行缺失 → 措施与规费的基数不成立 → C/I/K/M 不出数。
            # 不能把 B1 当 0：单价措施费里必然含人工，当 0 会低估且缺源检测不触发。
            缺源.append("单价措施人工（B1）")
            rows = [("一", "分部分项工程费", str(A)), ("二", "单价措施费", str(B)),
                    ("五", "总价措施费", None), ("四", "其他项目费（五类）", str(O)),
                    ("九", "规费", None), ("十一", "税金(简易 3%+附加/一般 9%)", None),
                    ("十三", "工程总造价", None)]
            return {"rows": rows, "total": None, "A": A, "B": B, "C": None, "O": O,
                    "I": None, "K": None, "other": other, "缺源": 缺源, "明细": None,
                    "rows_sum": None, "B1": None}
        B1 = money(B1)'''
assert old in s
s = s.replace(old, new, 1)

# ③ 明细里体现 B1 来源
s = s.replace('''            "C 总价措施费": {"基数": str(money(A1 + B1)),
                          "构成": {"安全文明环保": str(r["安全文明环保"]),''',
'''            "C 总价措施费": {"基数": str(money(A1 + B1)),
                          "基数构成": {"人工费 A1": str(money(A1)),
                                     "单价措施人工 B1": str(money(B1))},
                          "构成": {"安全文明环保": str(r["安全文明环保"]),''', 1)
s = s.replace('''            "I 规费": {"基数": str(money(A1 + A2 + B1)),
                      "构成": {"社保": str(r["社保"]), "公积金": str(r["公积金"]),''',
'''            "I 规费": {"基数": str(money(A1 + A2 + B1)),
                      "基数构成": {"人工费 A1": str(money(A1)), "机械费 A2": str(money(A2)),
                                 "单价措施人工 B1": str(money(B1))},
                      "构成": {"社保": str(r["社保"]), "公积金": str(r["公积金"]),''', 1)
# ④ 返回里带 B1
s = s.replace('''                "K": K, "other": other, "缺源": 缺源, "明细": 明细,''',
              '''                "K": K, "other": other, "缺源": 缺源, "明细": 明细, "B1": str(B1),''', 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s)
print('summarize：B1 独立入参；sources 值域校验；B1 缺 → C/I/K/M None')
