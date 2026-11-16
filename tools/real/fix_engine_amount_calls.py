# -*- coding: utf-8 -*-
"""set-composition / replay 的 impact 改用 _engine_amount_ex（需 item_id）。"""
p = r'tools\cli.py'
s = open(p, encoding='utf-8-sig').read()
s = s.replace('''    _imp = _impact(row["code"],
                   _engine_amount(_qty, [(b["quota"], b["content"]) for b in before]),
                   _engine_amount(_qty, comps),''',
'''    _imp = _impact(row["code"],
                   _engine_amount_ex(con, row["id"], _qty,
                                     [(b["quota"], b["content"]) for b in before]),
                   _engine_amount_ex(con, row["id"], _qty, comps),''', 1)
s = s.replace('''        _imp = _impact(item["code"],
                       _engine_amount(_qty, [(b["quota_code"], b["content"]) for b in before]),''',
'''        _imp = _impact(item["code"],
                       _engine_amount_ex(con, item["id"], _qty,
                                         [(b["quota_code"], b["content"]) for b in before]),''', 1)
s = s.replace('''        _imp = _impact(target,
                       _engine_amount(_qty, [(x[0], x[1]) for x in payload.get("comps", [])]),
                       _engine_amount(_qty, [(q, c) for q, c in payload.get("comps", [])]),''',
'''        _imp = _impact(target,
                       _engine_amount_ex(con, item["id"], _qty,
                                         [(x[0], x[1]) for x in payload.get("comps", [])]),
                       _engine_amount_ex(con, item["id"], _qty,
                                         [(q, c) for q, c in payload.get("comps", [])]),''', 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s)
import re
left = [l for l in s.splitlines() if re.search(r'_engine_amount\(', l)]
print('仍调用旧 _engine_amount 的行：', left or '无')
