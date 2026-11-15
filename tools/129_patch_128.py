# -*- coding: utf-8 -*-
"""修 128：2024 去重 + bq_rule 作为第二候选源。"""
import io

p = r"D:\dsh\计价软件\tools\128_2024_unit_inherit.py"
s = io.open(p, encoding='utf-8').read()
s = s.replace(
    "g24 = [dict(r) for r in con.execute(\"SELECT code,name FROM bq_index WHERE lib='2024'\")]",
    "_seen = set()\ng24 = []\nfor r in con.execute(\"SELECT code,name FROM bq_index WHERE lib='2024'\"):\n"
    "    if r['code'] and r['code'] not in _seen:\n        _seen.add(r['code'])\n        g24.append(dict(r))")
s = s.replace(
    "    if cands:\n        units = sorted(set(norm(u) for _, u in cands))\n        inherit = '/'.join(units)\n",
    "    if cands:\n        units = sorted(set(norm(u) for _, u in cands))\n        inherit = '/'.join(units)\n"
    "    elif rule13.get(code):\n        inherit = '/'.join(sorted(set(norm(u) for u in rule13[code])))\n"
    "    if cands and rule13.get(code):\n        u1 = set(norm(u) for _, u in cands)\n"
    "        u2 = set(norm(u) for u in rule13[code])\n"
    "        if u1 and u2 and not (u1 & u2):\n"
    "            inherit = '/'.join(sorted(u1 | u2)) + '（两源不一致）'\n")
io.open(p, 'w', encoding='utf-8').write(s)
print('patched', 'rule13.get(code)' in s)
