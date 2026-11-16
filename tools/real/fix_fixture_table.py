# -*- coding: utf-8 -*-
p = r'tools\real\make_w2_fixture.py'
s = open(p, encoding='utf-8-sig').read()
s = s.replace('''con = sqlite3.connect(os.path.join(D, 'project.db'))
con.execute("delete from project_summary")''',
'''con = sqlite3.connect(os.path.join(D, 'project.db'))
# import-csv 路径不建汇总表；按 cli._ensure_import_schema 的同一结构建（不另立 schema）
con.execute("""CREATE TABLE IF NOT EXISTS project_summary(
    id INTEGER PRIMARY KEY, label TEXT, amount NUMERIC, src TEXT)""")
con.execute("delete from project_summary")''', 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('夹具脚本已补建表')
