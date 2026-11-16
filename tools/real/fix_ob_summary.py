# -*- coding: utf-8 -*-
"""P0 第三轮：
   ① O/B 改回 project_summary 汇总行（空/缺行 → 0 + 缺源），不再用 other_item/measure_item 明细
   ② init 增加 --classification，口径判定表第 3 级可登记
"""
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
new = '''    # 组规（2026-11-10 定，2026-11-16 再次确认）：**汇总金额一律取 project_summary 汇总行**，
    # 明细表（measure_item / other_item）只用于「能否复算」判定，不得替代汇总金额。
    # 界面实测 measure_item Σ=186,875.77 与汇总差 71,054.12（恰为安全文明施工措施费）→ 重复计入。
    tabs = _tables(con)

    def _summary_row(*needles):
        """在 project_summary 里按标签子串找汇总行；找不到或金额为空 → (None, 标签)。"""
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
    other_rows = []
    if o_val is not None:
        other_rows = [(o_lab, str(o_val))]'''
assert old in s
s = s.replace(old, new, 1)

# 缺源标签带上来源行名，便于追溯
s = s.replace('''            "O": str(res.get("O")), "B": str(res.get("B")),''',
              '''            "O": str(res.get("O")), "B": str(res.get("B")),
            "O_行": o_lab if o_val is not None else None,
            "B_行": b_lab if b_val is not None else None,''', 1)

# init --classification
old_init = '''    p = sub.add_parser("init"); p.add_argument("--dir", required=True)'''
new_init = '''    p = sub.add_parser("init"); p.add_argument("--dir", required=True)
    p.add_argument("--classification", default="",
                   help="登记口径判定的第 3 级证据（如 sjms-04/06 或 JiangXi2004）；不填即未登记")'''
assert old_init in s
s = s.replace(old_init, new_init, 1)

old_set = '''        con.execute("insert into project(name,boq_standard,tax_method,created_at)"'''
new_set = '''        if getattr(a, "classification", ""):
            con.execute("ALTER TABLE project ADD COLUMN classification_id TEXT")
        con.execute("insert into project(name,boq_standard,tax_method,created_at)"'''
assert old_set in s
s = s.replace(old_set, new_set, 1)

old_after = '''                    (a.name, a.boq, a.tax))
    con.commit()
    print("OK init dir=%s name=%s boq=%s tax=%s" % (a.dir, a.name, a.boq, a.tax))'''
new_after = '''                    (a.name, a.boq, a.tax))
        if getattr(a, "classification", ""):
            con.execute("update project set classification_id=? where id=(select min(id) from project)",
                        (a.classification,))
            con.commit()
    con.commit()
    print("OK init dir=%s name=%s boq=%s tax=%s classification=%s"
          % (a.dir, a.name, a.boq, a.tax, getattr(a, "classification", "") or "未登记"))'''
assert old_after in s
s = s.replace(old_after, new_after, 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('O/B 改回汇总行 + init --classification 完成')
