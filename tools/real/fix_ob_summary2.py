# -*- coding: utf-8 -*-
p = r'tools\cli.py'
s = open(p, encoding='utf-8-sig').read()
old = '''    tabs = _tables(con)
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
               "单价措施": "有源" if meas_rows else "无源"}'''
new = '''    # 组规（2026-11-10 定，2026-11-16 复核）：汇总金额一律取 project_summary 汇总行，
    # 明细表只判「能否复算」，不得替代汇总金额。界面实测 measure_item Σ=186,875.77，
    # 与汇总差 71,054.12（恰为安全文明施工措施费）→ 明细重复计入，故不用明细。
    tabs = _tables(con)

    def _summary_row(*needles):
        if "project_summary" not in tabs:
            return None, "/".join(needles)
        for r in con.execute("select label,amount from project_summary order by id"):
            lab = str(r["label"] or "")
            if all(n in lab for n in needles) and r["amount"] is not None:
                return D(str(r["amount"])), lab
        return None, "/".join(needles)

    o_val, o_lab = _summary_row("其他项目")
    b_val, b_lab = _summary_row("单价措施")
    O = money(o_val if o_val is not None else D(0))
    B = money(b_val if b_val is not None else D(0))
    sources = {"其他项目": "有源" if o_val is not None else "无源",
               "单价措施": "有源" if b_val is not None else "无源",
               "单价措施人工额": D(0)}
    other_rows = [(o_lab, str(o_val))] if o_val is not None else []'''
assert old in s
s = s.replace(old, new, 1)
s = s.replace('''            "O": str(res.get("O")), "B": str(res.get("B")),''',
              '''            "O": str(res.get("O")), "B": str(res.get("B")),
            "O_行": o_lab if o_val is not None else None,
            "B_行": b_lab if b_val is not None else None,''', 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('O/B 已改回 project_summary 汇总行')
