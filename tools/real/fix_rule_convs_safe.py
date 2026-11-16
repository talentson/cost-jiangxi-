# -*- coding: utf-8 -*-
"""_rule_convs 容错：老库的 conversion_instance 可能没有 rule_uid/target/coef 列（编辑 schema 未建）。"""
p = r'tools\cli.py'
s = open(p, encoding='utf-8-sig').read()
old = '''    if "conversion_instance" not in _tables(con):
        return []
    rows = con.execute(
        "select id,rule_uid,rule_desc,target,coef from conversion_instance"
        " where item_id=? and quota_code=? and status<>'revoked' order by id",
        (item_id, quota)).fetchall()'''
new = '''    if "conversion_instance" not in _tables(con):
        return []
    cols = [r[1] for r in con.execute("PRAGMA table_info(conversion_instance)")]
    need = ("rule_uid", "rule_desc", "target", "coef")
    if not all(c in cols for c in need):
        return []          # 编辑 schema 未建：这一行上没有可消费的换算
    rows = con.execute(
        "select id,rule_uid,rule_desc,target,coef from conversion_instance"
        " where item_id=? and quota_code=? and status<>'revoked' order by id",
        (item_id, quota)).fetchall()'''
assert old in s
s = s.replace(old, new, 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('_rule_convs 已容错')

q = r'tests\test_conv_effective.py'
t = open(q, encoding='utf-8-sig').read()
t = t.replace('''    con = m._db(d)
    before = [x for x in m.compute_fee(con, '2013')['items'] if x['subs']][0]''',
'''    con = m._db(d)
    m._ensure_edit_schema(con)      # 换算列由编辑 schema 建（幂等）
    before = [x for x in m.compute_fee(con, '2013')['items'] if x['subs']][0]''', 1)
t = t.replace('''    con = m._db(d)
    item_id = con.execute("select id from boq_item where code='010606008001'").fetchone()[0]''',
'''    con = m._db(d)
    m._ensure_edit_schema(con)
    item_id = con.execute("select id from boq_item where code='010606008001'").fetchone()[0]''', 1)
open(q, 'w', encoding='utf-8', newline='\n').write(t)
import ast; ast.parse(t); print('测试补 _ensure_edit_schema')
