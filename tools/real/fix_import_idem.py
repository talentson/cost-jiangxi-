# -*- coding: utf-8 -*-
"""import-csv 幂等：同 code 先删旧清单与其子目/换算，再插入（原来 insert or replace 无唯一键 → 重复插入）。"""
p = r'tools\cli.py'
s = open(p, encoding='utf-8-sig').read()
old = '''            code = (r.get("编码") or "").strip()
            if not code:
                continue
            con.execute("insert or replace into boq_item(code,name,unit,qty) values(?,?,?,?)",
                        (code, r.get("名称", ""), r.get("单位", ""), r.get("工程量", "0")))
            item_id = con.execute("select id from boq_item where code=?", (code,)).fetchone()[0]
            con.execute("delete from boq_subitem where item_id=?", (item_id,))
            con.execute("delete from conversion_instance where item_id=?", (item_id,))'''
new = '''            code = (r.get("编码") or "").strip()
            if not code:
                continue
            # 幂等：boq_item 的 code 没有唯一键，`insert or replace` 会追加一行而不是覆盖，
            # 于是重复导入时子目与换算成倍累积（2026-11-16 实测：第二次导入 11→22）。
            # 正确做法：先按 code 删旧清单及其从属行，再插入新的。
            for old_row in con.execute("select id from boq_item where code=?", (code,)).fetchall():
                con.execute("delete from boq_subitem where item_id=?", (old_row[0],))
                con.execute("delete from conversion_instance where item_id=?", (old_row[0],))
                con.execute("delete from boq_item where id=?", (old_row[0],))
            con.execute("insert into boq_item(code,name,unit,qty) values(?,?,?,?)",
                        (code, r.get("名称", ""), r.get("单位", ""), r.get("工程量", "0")))
            item_id = con.execute("select id from boq_item where code=?", (code,)).fetchone()[0]'''
assert old in s
s = s.replace(old, new, 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('import-csv 幂等已修')
