# -*- coding: utf-8 -*-
"""撤回我对 tools\qa\impact_gate.py 的越界修改（Δ=0 规则交给测试实现）。"""
p = r'tools\qa\impact_gate.py'
s = open(p, encoding='utf-8-sig').read()
start = s.find('DELTA_ZERO_NEEDS_REASON = (')
end = s.find('def scan(', start)
if start != -1 and end != -1:
    s = s[:start] + s[end:]
    open(p, 'w', encoding='utf-8', newline='\n').write(s)
    import ast; ast.parse(s)
    print('已撤回：REMOVED', 'DELTA_ZERO_NEEDS_REASON' not in s)
else:
    print('未找到我的插入，无需撤回')
