# -*- coding: utf-8 -*-
"""total 列写入守卫：None 就写 SQL NULL，绝不写字符串 "None"（typeof 必须 null 或 real）。"""
p = r'tools\cli.py'
s = open(p, encoding='utf-8-sig').read()
old = '''    emit = bool(judged) and r["total"] is not None      # 出不出数，只在这一处判定
    con.execute("insert into fee_result(regime,payload,total,created_at)"
                " values(?,?,?,datetime('now'))",
                (regime, json.dumps(payload, ensure_ascii=False, default=str),
                 (str(r["total"]) if emit else None)))'''
new = '''    emit = bool(judged) and r["total"] is not None      # 出不出数，只在这一处判定
    _tot = str(r["total"]) if emit else None
    if _tot is not None and _tot.strip() in ("None", "null", ""):
        raise SystemExit("内部错误：total 被字符串化成 %r，拒绝写库" % _tot)
    con.execute("insert into fee_result(regime,payload,total,created_at)"
                " values(?,?,?,datetime('now'))",
                (regime, json.dumps(payload, ensure_ascii=False, default=str), _tot))'''
assert old in s
s = s.replace(old, new, 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('total 写入守卫已加')
