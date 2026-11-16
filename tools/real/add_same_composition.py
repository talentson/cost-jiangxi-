# -*- coding: utf-8 -*-
"""③ Δ=0 且前后一致 → reason_code=SAME_COMPOSITION（文书那两条真无变化的编辑）。"""
p = r'tools\cli.py'
s = open(p, encoding='utf-8-sig').read()
old = '''            try:
                d["delta_amount"] = str(money(D(after["amount"]) - D(before["amount"])))
            except Exception:'''
new = '''            try:
                _delta = money(D(after["amount"]) - D(before["amount"]))
                d["delta_amount"] = str(_delta)
                if _delta == 0:
                    # 真无变化 vs before 取晚了：只凭金额分不出，必须给码（2026-11-16 文书请求）
                    d["reason_code"] = reason_code or "SAME_COMPOSITION"
                    d["note"] = note or "本次改动与改前金额一致（真无变化，不是取不到 before）"
            except Exception:'''
assert old in s
s = s.replace(old, new, 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('SAME_COMPOSITION 已加')
