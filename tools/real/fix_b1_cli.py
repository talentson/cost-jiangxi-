# -*- coding: utf-8 -*-
"""cli：B1 从 project_summary「单价措施人工」取（缺→None）；sources 只放语义值。"""
p = r'tools\cli.py'
s = open(p, encoding='utf-8-sig').read()

old = '''    o_val, o_lab = _summary_row("其他项目")
    b_val, b_lab = _summary_row("单价措施")
    O = money(o_val if o_val is not None else D(0))
    B = money(b_val if b_val is not None else D(0))
    sources = {"其他项目": "有源" if o_val is not None else "无源",
               "单价措施": "有源" if b_val is not None else "无源",
               "单价措施人工额": "0"}
    other_rows = [(o_lab, str(o_val))] if o_val is not None else []
    res = engine.summarize(regime, A, A1, A1_adj, A2, O=O, B=B,
                           other=other_rows, sources=sources)'''
new = '''    o_val, o_lab = _summary_row("其他项目")
    b_val, b_lab = _summary_row("单价措施")
    b1_val, b1_lab = _summary_row("单价措施人工")
    O = money(o_val if o_val is not None else D(0))
    B = money(b_val if b_val is not None else D(0))
    # sources 只装语义（有源/无源）；B1 的**数值**走独立参数，不许再塞进 sources
    # （2026-11-16：上一版把 "单价措施人工额": "0" 塞进 sources，导致 B1 恒为 0、
    #   且缺源检测永远不触发，58,919.68 因此被低估）。
    sources = {"其他项目": "有源" if o_val is not None else "无源",
               "单价措施": "有源" if b_val is not None else "无源",
               "单价措施人工": "有源" if b1_val is not None else "无源"}
    other_rows = [(o_lab, str(o_val))] if o_val is not None else []
    res = engine.summarize(regime, A, A1, A1_adj, A2, O=O, B=B,
                           other=other_rows, sources=sources,
                           B1=b1_val if b1_val is not None else None)'''
assert old in s
s = s.replace(old, new, 1)

s = s.replace('''            "O_行": o_lab if o_val is not None else None,
            "B_行": b_lab if b_val is not None else None,''',
'''            "O_行": o_lab if o_val is not None else None,
            "B_行": b_lab if b_val is not None else None,
            "B1": str(b1_val) if b1_val is not None else None,
            "B1_行": b1_lab if b1_val is not None else None,''', 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('cli：B1 走 summary；sources 仅语义')
