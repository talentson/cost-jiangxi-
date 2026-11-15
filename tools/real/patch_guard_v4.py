# -*- coding: utf-8 -*-
import re
p = r'tools\real\run_t05_guarded.py'
s = open(p, encoding='utf-8').read()

# ① 修正 _变体 过滤：只在「本目录之后」出现 _变体 才排除（临时根本身在 _变体 下）
old = """        if '_变体' in f:
            continue
        parts = f.split(os.sep)
        if not any(p.startswith('白改黑-') for p in parts):
            continue"""
new = """        parts = f.split(os.sep)
        idx = next((i for i, q in enumerate(parts) if q.startswith('白改黑-')), None)
        if idx is None:
            continue
        if '_变体' in parts[idx + 1:]:
            continue"""
assert old in s
s = s.replace(old, new, 1)

# ② 双向对账/可算：由本次运行读产物实算
old2 = """        '双向对账': st.get('双向对账') or {},"""
new2 = """        '双向对账': sums,"""
assert old2 in s
s = s.replace(old2, new2, 1)

# 在 before/after 之后插入 sums 计算
anchor = "    changed = [k for k in after if k not in before or after[k] != before[k]]"
ins = """    sums = {'CITY合计': 0.0, 'PROVINCE合计': 0.0, '可算合计': 0, '本数': len(after),
            '口径': "分口径价差合计['CITY_市本级'] / ['PROVINCE_全省']；由本次运行读产物实算"}
    for k in after:
        try:
            d = json.load(open(os.path.join(FORMAL, k), encoding='utf-8'))
        except Exception:
            continue
        ps = d.get('分口径价差合计') or d.get('分口径合计') or {}
        c = ps.get('CITY_市本级'); pr = ps.get('PROVINCE_全省')
        if c not in (None, ''):
            sums['CITY合计'] += float(c)
        if pr not in (None, ''):
            sums['PROVINCE合计'] += float(pr)
        cnt = d.get('可算行')
        if isinstance(cnt, int):
            sums['可算合计'] += cnt
    sums['CITY合计'] = round(sums['CITY合计'], 2)
    sums['PROVINCE合计'] = round(sums['PROVINCE合计'], 2)
"""
assert anchor in s
s = s.replace(anchor, ins + anchor, 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s)
print('GUARD_V4 AST OK')
print('_变体 过滤修正:', "parts[idx + 1:]" in s, '｜ sums 实算:', "双向对账': sums" in s)
