# -*- coding: utf-8 -*-
"""payload.items[].subs[].cost_split：六个费用项的前值/后值/增量，使“ΔU == Σ增量”可验。"""
p = r'tools\cli.py'
s = open(p, encoding='utf-8-sig').read()

old = '''                _cv_rows = _rule_convs(con, it.get("id"), quota)
                _tr, _n_applied = _apply_rule_convs(cons, _cv_rows)'''
new = '''                _cv_rows = _rule_convs(con, it.get("id"), quota)
                _cons_before = [dict(c) for c in cons]      # 换算前快照（费用项拆分用）
                _tr, _n_applied = _apply_rule_convs(cons, _cv_rows)'''
assert old in s
s = s.replace(old, new, 1)

# 在 subs.append 里加 cost_split
old2 = '''            subs.append({"quota": quota, "content": str(content), "cvs": cvs,
                         "unit_price": str(up["金额"]), "amount": str(sub_amount),'''
new2 = '''            _up0 = engine.unit_price(_cons_before, regime) if _cons_before is not None else up
            _keys = (("人工", "人工费"), ("材料", "材料费"), ("机械", "机械费"),
                     ("管理费", "管理费"), ("利润", "利润"), ("附加税", "附加税"))
            _split = {k: {"before": str(_up0.get(kk, D(0))), "after": str(up.get(kk, D(0))),
                          "delta": str(money(up.get(kk, D(0)) - _up0.get(kk, D(0))))}
                      for k, kk in _keys}
            subs.append({"quota": quota, "content": str(content), "cvs": cvs,
                         "unit_price": str(up["金额"]), "amount": str(sub_amount),
                         "cost_split": _split,
                         "cost_split_sum_delta": str(money(sum(
                             (up.get(kk, D(0)) - _up0.get(kk, D(0)) for _k, kk in _keys), D(0)))),'''
assert old2 in s
s = s.replace(old2, new2, 1)
# _cons_before 未定义时（demo 路径）置 None
s = s.replace('''        amount = D(0)
        subs = []
        for quota, content, cvs in it["subs"]:''',
'''        amount = D(0)
        subs = []
        for quota, content, cvs in it["subs"]:
            _cons_before = None''', 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('subs.cost_split 已加')
