# -*- coding: utf-8 -*-
"""_ensure_edit_schema 补 project.price_grade（编辑命令要用，但只有 import-boq-xlsx 建过它）。"""
p = r'tools\cli.py'
s = open(p, encoding='utf-8-sig').read()
old = '''    con.execute("""CREATE TABLE IF NOT EXISTS operation_log(
        id INTEGER PRIMARY KEY, ts TEXT, action TEXT, target TEXT, payload TEXT,
        result TEXT, operator TEXT)""")
    con.commit()'''
new = '''    cols = [r[1] for r in con.execute("PRAGMA table_info(project)")]
    for name, typ in (("price_grade", "TEXT"), ("caliber", "TEXT"), ("road", "TEXT"),
                      ("project_kind", "TEXT"), ("classification_id", "TEXT")):
        if name not in cols:
            con.execute("ALTER TABLE project ADD COLUMN %s %s" % (name, typ))
    con.execute("""CREATE TABLE IF NOT EXISTS operation_log(
        id INTEGER PRIMARY KEY, ts TEXT, action TEXT, target TEXT, payload TEXT,
        result TEXT, operator TEXT)""")
    con.commit()'''
assert old in s
s = s.replace(old, new, 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('_ensure_edit_schema 补齐 project 列')
