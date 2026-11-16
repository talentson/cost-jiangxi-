# -*- coding: utf-8 -*-
p = r'tools\cli.py'
s = open(p, encoding='utf-8-sig').read()
old = '''                "unit_price": sb.get("unit_price"), "amount": sb.get("amount"),
                "traces": sb.get("traces") or []}'''
new = '''                "unit_price": sb.get("unit_price"), "amount": sb.get("amount"),
                "cost_split": sb.get("cost_split"),
                "cost_split_sum_delta": sb.get("cost_split_sum_delta"),
                "traces": sb.get("traces") or []}'''
assert old in s
s = s.replace(old, new, 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('_sub_json 已带 cost_split')
