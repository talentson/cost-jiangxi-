# -*- coding: utf-8 -*-
p = r'tools\cli.py'
s = open(p, encoding='utf-8-sig').read()

old = '''    if con.execute("select count(*) from project").fetchone()[0] == 0:
        con.execute("insert into project(name,boq_standard,tax_method,created_at)"
                    " values(?,?,?,datetime('now'))",
                    (a.name, a.boq, a.tax))
    con.commit()
    con.close()
    print("OK init dir=%s name=%s boq=%s tax=%s" % (a.dir, a.name, a.boq, a.tax))'''
new = '''    if con.execute("select count(*) from project").fetchone()[0] == 0:
        con.execute("insert into project(name,boq_standard,tax_method,created_at)"
                    " values(?,?,?,datetime('now'))",
                    (a.name, a.boq, a.tax))
    cls = getattr(a, "classification", "") or ""
    if cls:
        cols = [r[1] for r in con.execute("PRAGMA table_info(project)")]
        if "classification_id" not in cols:
            con.execute("ALTER TABLE project ADD COLUMN classification_id TEXT")
        con.execute("update project set classification_id=? where id=(select min(id) from project)",
                    (cls,))
    con.commit()
    con.close()
    print("OK init dir=%s name=%s boq=%s tax=%s classification=%s"
          % (a.dir, a.name, a.boq, a.tax, cls or "未登记"))'''
assert old in s
s = s.replace(old, new, 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('init --classification 已加')
