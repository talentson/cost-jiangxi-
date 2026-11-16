# -*- coding: utf-8 -*-
"""P0 修复二：compute_fee 从库取 O/B（无源=0 并标缺源）；cmd_fee 出「口径判定表」，口径未定不出 total。"""
p = r'tools\cli.py'
s = open(p, encoding='utf-8-sig').read()

# ① compute_fee：取 O/B
old = '''    A, A1, A2 = money(A), money(A1), money(A2)
    res = engine.summarize(regime, A, A1, A1_adj, A2)'''
new = '''    A, A1, A2 = money(A), money(A1), money(A2)
    # O（其他项目费）/ B（单价措施费）只从库内取；无源即 0 并标「无源」。
    # 禁止回落 calc_boq_poc.OTHER_ITEMS / MEASURE_2013 的演示常量（2026-11-16 P0）。
    tabs = _tables(con)
    other_rows, meas_rows = [], []
    if "other_item" in tabs:
        other_rows = [(r["name"], r["amount"]) for r in
                      con.execute("select name,amount from other_item order by id")
                      if r["amount"] is not None]
    if "measure_item" in tabs:
        meas_rows = [(r["code"], r["name"], r["amount"]) for r in
                     con.execute("select code,name,amount from measure_item order by id")
                     if r["amount"] is not None]
    O = money(sum((D(str(a)) for _n, a in other_rows), D(0)))
    B = money(sum((D(str(a)) for _c, _n, a in meas_rows), D(0)))
    sources = {"其他项目": "有源" if other_rows else "无源",
               "单价措施": "有源" if meas_rows else "无源"}
    res = engine.summarize(regime, A, A1, A1_adj, A2, O=O, B=B,
                           other=other_rows, sources=sources)'''
assert old in s
s = s.replace(old, new, 1)

# ② res 里带出来源，供 cmd_fee 写 payload
old2 = '''    return {"items": out_items, "missing": missing, "has_priced": has_priced,
            "unmatched_quota": unmatched,'''
new2 = '''    return {"items": out_items, "missing": missing, "has_priced": has_priced,
            "unmatched_quota": unmatched,
            "O": str(res.get("O")), "B": str(res.get("B")),
            "缺源": res.get("缺源") or [], "rows_sum": res.get("rows_sum"),'''
assert old2 in s
s = s.replace(old2, new2, 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('compute_fee 取 O/B 完成')
