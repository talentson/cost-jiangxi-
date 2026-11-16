# -*- coding: utf-8 -*-
# ARCHIVED：一次性改写脚本（已执行完毕），正文含决策前作废值 140092.10
# ——它是"当时把旧断言换掉"的证据串，删掉等于毁证据；仅供历史对照，不得引用。
"""p5_from_project：读出 project_summary 作 O/B/B1 来源；无汇总行 → 缺源即拒出（不出总造价）。
   demo_run：断言改为新契约（总造价必须是 ?、XML 走缺源拒出、口径标待核实）。
"""
p = r'tools\interface\p5_from_project.py'
s = open(p, encoding='utf-8-sig').read()

anchor = "def main():"
helper = '''def read_summary(proj_dir):
    """从 project.db 的 project_summary 取 O/B/B1（组规：汇总金额只取汇总行）。

    返回 (summary, 是否有源)。无该表或无行 → 各项 0 + sources 标无源，且 has=False。
    """
    db = os.path.join(proj_dir, "project.db")
    summary = {"O": "0", "B": "0", "B1": "0", "other": [],
               "sources": {"其他项目": "无源", "单价措施": "无源", "单价措施人工额": "无源"}}
    if not os.path.exists(db):
        return summary, False
    con = sqlite3.connect(db)
    con.row_factory = sqlite3.Row
    try:
        tabs = [r[0] for r in con.execute("select name from sqlite_master where type='table'")]
        if "project_summary" not in tabs:
            return summary, False
        rows = [(str(r["label"] or ""), r["amount"]) for r in
                con.execute("select label,amount from project_summary order by id")]
    finally:
        con.close()
    if not rows:
        return summary, False

    def _pick(*needles):
        for lab, amt in rows:
            if all(n in lab for n in needles) and amt is not None:
                return str(amt), lab
        return None, None

    o, o_lab = _pick("其他项目")
    b, b_lab = _pick("单价措施")
    b1, b1_lab = _pick("单价措施", "人工")
    if o is not None:
        summary["O"] = o
        summary["sources"]["其他项目"] = "有源"
        summary["other"] = [(o_lab, o)]
    if b is not None:
        summary["B"] = b
        summary["sources"]["单价措施"] = "有源"
    if b1 is not None:
        summary["B1"] = b1
        summary["sources"]["单价措施人工额"] = "有源"
    return summary, True


'''
assert anchor in s and 'def read_summary' not in s
s = s.replace(anchor, helper + anchor, 1)

old = '''    rows = engine_rows(priced, regime)

    tag = "2017简易" if regime == "2013j" else "2017一般"
    root, meta = P5.build(tag, regime, items=rows, features={})'''
new = '''    rows = engine_rows(priced, regime)

    # 组规：总造价必须能追到 project_summary。无汇总行 → 缺源即拒出，绝不凭演示常量凑数。
    summary, has_src = read_summary(a.dir)
    if not has_src:
        print("ERROR 缺源即拒出：project.db 无 project_summary 汇总行，"
              "总造价无从追溯（不出总造价、不导电子标书）；"
              "本批只能作缺源试算件", file=sys.stderr)
        print("TOTAL_UNVERIFIED 缺源·不出数；O/B/B1 均未取到汇总行", file=sys.stderr)
        raise SystemExit(2)

    tag = "2017简易" if regime == "2013j" else "2017一般"
    root, meta = P5.build(tag, regime, items=rows, features={}, summary=summary)'''
assert old in s
s = s.replace(old, new, 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('p5_from_project：缺源即拒出 + summary 传入')

# demo_run 断言
q = r'tools\demo_run.py'
t = open(q, encoding='utf-8-sig').read()
t = t.replace('''    cal24 = "待核实" if "CALIBER_STATUS=待核实" in out24 else "未标记"
    cal13 = "可用" if "CALIBER_STATUS=可用" in out13 else "未标记"''',
'''    # 新契约：CALC_STATUS 只表示试算，口径结论单独出现在「口径判定表」里
    cal24 = "待核实" if "口径待核实" in out24 else "未标记"
    cal13 = "试算" if "试算（口径未参与判定）" in out13 else "未标记"''', 1)
t = t.replace('''        ("2013 总造价", tot13 == "140092.10"),
        ("2024 口径标待核实", cal24 == "待核实"),
        ("报表数=4", reports == 4),
        ("XML schema PASS", schema == "PASS"),''',
'''        ("2013 总造价=缺源·不出数", tot13 in ("?", "")),
        ("2024 口径标待核实", cal24 == "待核实"),
        ("报表数=4", reports == 4),
        ("XML 缺源拒出（不导总造价）", "缺源即拒出" in outx or "TOTAL_UNVERIFIED" in outx),''', 1)
open(q, 'w', encoding='utf-8', newline='\n').write(t)
import ast; ast.parse(t); print('demo_run 断言已改')
