# -*- coding: utf-8 -*-
"""让 summarize 自己给出「规费/税金/总价措施」的基数与费率分解，避免下游重算第二份。"""
p = r'tools\engine\calc_boq_poc.py'
s = open(p, encoding='utf-8-sig').read()

old13 = '''        _assert_rows_sum(M, rows)
        return {"rows": rows, "total": M, "A": A, "B": B, "C": C, "O": O, "I": I,
                "K": K, "other": other, "缺源": 缺源,'''
new13 = '''        _assert_rows_sum(M, rows)
        # 差额分解：让每个派生金额自己报「基数、费率、金额」，下游不必也不许重算第二份。
        明细 = {
            "C 总价措施费": {"基数": str(money(A1 + B1)),
                          "构成": {"安全文明环保": str(r["安全文明环保"]),
                                 "临时设施": str(r["临时设施"]),
                                 "其他总价措施": str(r["其他总价措施"])},
                          "金额": str(C)},
            "I 规费": {"基数": str(money(A1 + A2 + B1)),
                      "构成": {"社保": str(r["社保"]), "公积金": str(r["公积金"]),
                             "排污": str(r["排污"])}, "金额": str(I)},
            "K 税金": {"基数": str(money(A + B + C + O + I)), "费率": str(r["税金"]),
                      "金额": str(K)},
        }
        return {"rows": rows, "total": M, "A": A, "B": B, "C": C, "O": O, "I": I,
                "K": K, "other": other, "缺源": 缺源, "明细": 明细,'''
assert old13 in s
s = s.replace(old13, new13, 1)

old24 = '''    _assert_rows_sum(total, rows)
    return {"rows": rows, "total": total, "A": A, "M": M2, "O": O, "V": V,'''
new24 = '''    _assert_rows_sum(total, rows)
    明细 = {
        "2 措施项目费": {"基数": str(A1),
                        "构成": {"安全生产": str(r["安全生产"]), "文明施工": str(r["文明施工"]),
                               "环境保护": str(r["环境保护"]), "临时设施": str(r["临时设施"])},
                        "金额": str(M2)},
        "4 增值税": {"基数": str(taxable), "费率": str(r["增值税"]), "金额": str(V)},
    }
    return {"rows": rows, "total": total, "A": A, "M": M2, "O": O, "V": V,
            "明细": 明细,'''
assert old24 in s
s = s.replace(old24, new24, 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('summarize 已返回 明细（基数/费率/金额）')

# cmd_fee payload 带上明细
q = r'tools\cli.py'
t = open(q, encoding='utf-8-sig').read()
t = t.replace('''               "规费税金来源": ("规费/税金按取费公式计算（基数 A1/A2 × 费率表），不是 project_summary 照抄；"''',
              '''               "差额分解": r.get("明细"),
               "规费税金来源": ("规费/税金按取费公式计算（基数 A1/A2 × 费率表），不是 project_summary 照抄；"''', 1)
t = t.replace('''            "sources": sources,''', '''            "sources": sources, "明细": res.get("明细"),''', 1)
open(q, 'w', encoding='utf-8', newline='\n').write(t)
import ast; ast.parse(t); print('payload 增加 差额分解')
