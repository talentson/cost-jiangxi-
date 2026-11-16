# -*- coding: utf-8 -*-
"""修 O/B 来源标签：按 sources 判有源/无源，不再用“值是否等于 0”猜（0 也可能有源）。"""
p = r'tools\cli.py'
s = open(p, encoding='utf-8-sig').read()
old = '''    print("其他项目费=%s（%s）｜单价措施费=%s（%s）｜缺源：%s"
          % (r["O"], "有源" if r["O"] != "0" else "无源或 0",
             r["B"], "有源" if r["B"] != "0" else "无源或 0",
             "、".join(r["缺源"]) or "无"))'''
new = '''    _src = r.get("sources") or {}
    print("其他项目费=%s（%s）｜单价措施费=%s（%s）｜缺源：%s"
          % (r["O"], _src.get("其他项目", "未知"),
             r["B"], _src.get("单价措施", "未知"),
             "、".join(r["缺源"]) or "无"))'''
assert old in s
s = s.replace(old, new, 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('O/B 来源标签已按 sources 显示')
