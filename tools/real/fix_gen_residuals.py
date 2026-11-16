# -*- coding: utf-8 -*-
"""清掉两处残留：v35 注释里的字面量、from_engine 那 6 处（抽 b1）。"""
p = r'tools\interface\p5_gen_v35.py'
s = open(p, encoding='utf-8-sig').read()
s = s.replace('''    # 不得回落到 C.MEASURE_2013 / C.OTHER_ITEMS —— 那是演示常量（2026-11-16 断源）。''',
              '''    # 不得回落到 calc_boq_poc 的演示常量（单价措施费/其他项目明细）——2026-11-16 断源。''')
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s)
print('v35 常量字面量 =', s.count('MEASURE_2013') + s.count('OTHER_ITEMS'))

p2 = r'tools\interface\p5_gen_from_engine.py'
s2 = open(p2, encoding='utf-8-sig').read()
s2 = s2.replace('''                    D(A1) + D(C.MEASURE_2013["单价措施人工"]), r["安全文明环保"],
                    C.money((A1 + C.money(C.MEASURE_2013["单价措施人工"])) * D(r["安全文明环保"]) / 100))''',
'''                    D(A1) + b1, r["安全文明环保"],
                    C.money((A1 + b1) * D(r["安全文明环保"]) / 100))''')
s2 = s2.replace('''                    D(A1) + D(C.MEASURE_2013["单价措施人工"]), r["临时设施"],
                    C.money((A1 + C.money(C.MEASURE_2013["单价措施人工"])) * D(r["临时设施"]) / 100))''',
'''                    D(A1) + b1, r["临时设施"],
                    C.money((A1 + b1) * D(r["临时设施"]) / 100))''')
s2 = s2.replace('''                    D(A1) + D(C.MEASURE_2013["单价措施人工"]), r["其他总价措施"],
                    C.money((A1 + C.money(C.MEASURE_2013["单价措施人工"])) * D(r["其他总价措施"]) / 100))''',
'''                    D(A1) + b1, r["其他总价措施"],
                    C.money((A1 + b1) * D(r["其他总价措施"]) / 100))''')
open(p2, 'w', encoding='utf-8', newline='\n').write(s2)
import ast; ast.parse(s2)
print('from_engine 常量字面量 =', s2.count('MEASURE_2013') + s2.count('OTHER_ITEMS'), '｜ b1 出现', s2.count('b1'))
