# -*- coding: utf-8 -*-
"""① :563 O/B 改 None 安全写法；② 该 return dict 内所有可能为 None 的字段统一走 _s()。"""
p = r'tools\cli.py'
s = open(p, encoding='utf-8-sig').read()

# 在 compute_fee 开头加 _s 助手
old_head = '''def compute_fee(con, regime):
    """取费主体（无副作用，不写库）。返回结构化结果，供 CLI / Web 共用。"""'''
new_head = '''def compute_fee(con, regime):
    """取费主体（无副作用，不写库）。返回结构化结果，供 CLI / Web 共用。

    硬约束（2026-11-16）：**返回值里的 None 一律不许经过 str()**——`str(None)` 会得到
    字符串 'None'，让“没有值”看起来像“有值”，下游每个调用方都得自己防。
    统一用 _s()：None → None，其余 → str。
    """
    def _s(v):
        return None if v is None else str(v)'''
assert old_head in s
s = s.replace(old_head, new_head, 1)

s = s.replace('''            "O": str(res.get("O")), "B": str(res.get("B")),''',
              '''            "O": _s(res.get("O")), "B": _s(res.get("B")),''', 1)
s = s.replace('''            "B1": str(b1_val) if b1_val is not None else None,''',
              '''            "B1": _s(b1_val),''', 1)
s = s.replace('''            "A": str(A), "A1": str(A1),
            "A1_adj": str(A1_adj), "A2": str(A2),''',
              '''            "A": _s(A), "A1": _s(A1),
            "A1_adj": _s(A1_adj), "A2": _s(A2),''', 1)
s = s.replace('''            "total": (str(res["total"]) if res["total"] is not None else None),''',
              '''            "total": _s(res.get("total")),''', 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('compute_fee 内 None 不再经 str()')

# 静态判据：compute_fee 的 str( 不得包住可能 None 的字段
import re
src = open(p, encoding='utf-8').read().splitlines()
i0 = next(i for i,l in enumerate(src) if l.startswith('def compute_fee'))
i1 = next(i for i,l in enumerate(src) if l.startswith('def compute_direct'))
bad = [ (i+1,l.strip()) for i in range(i0,i1) if re.search(r'"(O|B|B1|A|A1|A1_adj|A2|total)":\s*str\(', src[i]) ]
print('仍用 str() 包可能 None 的字段：', bad or '无')
