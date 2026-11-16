# -*- coding: utf-8 -*-
"""revoke-conv：before 必须在置 revoked **之前**取（否则前后同一状态，Δ 恒为 0）。"""
p = r'tools\cli.py'
s = open(p, encoding='utf-8-sig').read()
old = '''        con.execute("update conversion_instance set status='revoked' where id=?", (r["id"],))
        _item = con.execute("select id,code,qty from boq_item where id=?",
                            (r["item_id"],)).fetchone()'''
new = '''        # 先算 before（换算仍生效时的金额），再置 revoked 算 after —— 顺序反了会让 Δ 恒为 0
        _item = con.execute("select id,code,qty from boq_item where id=?",
                            (r["item_id"],)).fetchone()'''
assert old in s
s = s.replace(old, new, 1)
s = s.replace('''                       "engine_recalc（撤销该换算后重算）", "recorded")''',
'''                       "engine_recalc（撤销该换算后重算）", "recorded")
        con.execute("update conversion_instance set status='revoked' where id=?", (r["id"],))''', 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('revoke-conv 取值顺序已修')
