# -*- coding: utf-8 -*-
"""断源第三批：v35 / from_engine 的 O/B/B1 全部改为传入（无源→0+缺源），并把常量调用清零。"""
import re

# ① p5_gen_v35.py
p = r'tools\interface\p5_gen_v35.py'
s = open(p, encoding='utf-8-sig').read()
s = s.replace("def build(tag, regime, items=None, features=None):",
              "def build(tag, regime, items=None, features=None, summary=None):", 1)
s = s.replace('''    res = C.summarize(regime, A, A1, A1_adj, A2)''',
'''    # O/B/B1 一律由调用方传入（读 project_summary）；取不到就是 0 + 缺源。
    # 不得回落到 C.MEASURE_2013 / C.OTHER_ITEMS —— 那是演示常量（2026-11-16 断源）。
    summ = summary or {}
    _sources = summ.get("sources") or {"其他项目": "无源", "单价措施": "无源",
                                       "单价措施人工额": "无源"}
    res = C.summarize(regime, A, A1, A1_adj, A2,
                      O=C.money(C.D(str(summ.get("O", 0)))),
                      B=C.money(C.D(str(summ.get("B", 0)))),
                      other=summ.get("other") or [], sources=_sources)''', 1)
s = s.replace('''    b1 = C.money(C.MEASURE_2013["单价措施人工"])''',
              '''    b1 = C.money(C.D(str((summary or {}).get("B1", 0))))   # 单价措施人工：无源=0''', 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s)
print('v35：O/B/B1 已断源；常量残留 =', s.count('MEASURE_2013') + s.count('OTHER_ITEMS'))

# ② p5_gen_from_engine.py
p2 = r'tools\interface\p5_gen_from_engine.py'
s2 = open(p2, encoding='utf-8-sig').read()
s2 = s2.replace("def build(xsd_path, tag, regime, combos_meta):",
                "def build(xsd_path, tag, regime, combos_meta, summary=None):", 1)
s2 = s2.replace('''    if is2013:''',
'''    _summ = summary or {}
    b1 = C.money(C.D(str(_summ.get("B1", 0))))     # 单价措施人工：无源=0，不再读常量
    if is2013:''', 1)
s2 = re.sub(r'C\.money\(C\.D\(C\.MEASURE_2013\["单价措施人工"\]\)\)', 'b1', s2)
s2 = re.sub(r'C\.D\(C\.MEASURE_2013\["单价措施人工"\]\)', 'b1', s2)
s2 = s2.replace('''    res = C.summarize(regime, A, A1, A1_adj, A2)''',
'''    res = C.summarize(regime, A, A1, A1_adj, A2,
                      O=C.money(C.D(str(_summ.get("O", 0)))),
                      B=C.money(C.D(str(_summ.get("B", 0)))),
                      other=_summ.get("other") or [],
                      sources=_summ.get("sources") or {"其他项目": "无源", "单价措施": "无源",
                                                       "单价措施人工额": "无源"})''', 1)
open(p2, 'w', encoding='utf-8', newline='\n').write(s2)
import ast; ast.parse(s2)
print('from_engine：常量残留 =', s2.count('MEASURE_2013') + s2.count('OTHER_ITEMS'), '｜ b1 引用', s2.count('b1'))
