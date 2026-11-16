# -*- coding: utf-8 -*-
"""适配层：Decimal → float（project.db 既有列按 float 写入，boq_xlsx 路径也是如此）。"""
p = r'tools\cli.py'
s = open(p, encoding='utf-8-sig').read()
old = '''            boq.append({"code": b.code, "name": b.name, "feature": b.feature,
                        "unit": b.unit, "qty": qty, "price": price, "amount": amount,
                        "amount_calc": amount_calc, "amount_diff": diff,
                        "code_ok": code_ok, "row": seq, "section": sec.name})'''
new = '''            def _f(v):
                return None if v is None else float(v)

            boq.append({"code": b.code, "name": b.name, "feature": b.feature,
                        "unit": b.unit, "qty": _f(qty), "price": _f(price), "amount": _f(amount),
                        "amount_calc": _f(amount_calc), "amount_diff": _f(diff),
                        "code_ok": code_ok, "row": seq, "section": sec.name})'''
assert old in s
s = s.replace(old, new, 1)
s = s.replace('            "sum_amount": total},', '            "sum_amount": float(total)},', 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('Decimal→float 已改')
