# -*- coding: utf-8 -*-
p = r'tools\real\verify_sjms_loop.py'
s = open(p, encoding='utf-8-sig').read()
s = s.replace("print('\\nA(本次重算) = %.2f ｜ fee_result.total = %s ｜ Σ组成行 = %s ｜ 差额行 = %d'\n      % (tot, r[0]['total'], p['rows_sum'], bad))",
"print('\\nA(本次重算) = %.2f ｜ fee_result.total = %s ｜ Σ组成行 = %s ｜ 差额行 = %d'\n      % (tot, r[0]['total'], p['rows_sum'], bad))", 1)
s = s.replace("rows = [D(x[2]) for x in p['rows'] if '总造价' not in str(x[1])]",
              "rows = [D(x[2]) for x in p['rows'] if '总造价' not in str(x[1]) and x[2] is not None]", 1)
s = s.replace('''print('Σ rows = %s ｜ 恒等式 Σrows==total : %s ｜ Σ(单价×量)==清单合价 : %s'
      % (money(sum(rows, D(0))),
         'PASS' if money(sum(rows, D(0))) == D(str(r[0]['total'])) else 'FAIL',
         'PASS' if bad == 0 else 'FAIL'))''',
'''_tot = r[0]['total']
print('Σ rows(仅非空行) = %s ｜ fee_result.total = %s ｜ Σ(单价×量)==清单合价 : %s'
      % (money(sum(rows, D(0))), _tot, 'PASS' if bad == 0 else 'FAIL'))
print('恒等式 Σrows==total : %s'
      % ('N/A（缺源不出数）' if _tot is None
         else ('PASS' if money(sum(rows, D(0))) == D(str(_tot)) else 'FAIL')))''', 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('verify_sjms_loop 已处理缺源态')
