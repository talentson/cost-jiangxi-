# -*- coding: utf-8 -*-
"""cmd_report：fee_result.total 为空时按契约「缺源即拒出」，不再抛栈（也让 demo_run 能识别为预期拒绝）。"""
p = r'tools\cli.py'
s = open(p, encoding='utf-8-sig').read()
old = '''def cmd_report(a):
    con = _db(a.dir)
    require_tax_confirmed(con)          # 计税未确认：审定报表不出
    last = con.execute("select * from fee_result order by id desc limit 1").fetchone()'''
new = '''def cmd_report(a):
    con = _db(a.dir)
    require_tax_confirmed(con)          # 计税未确认：审定报表不出
    last = con.execute("select * from fee_result order by id desc limit 1").fetchone()
    if last is not None and last["total"] is None:
        # 契约：总造价缺源 → 缺源即拒出，不出报表（与 export-xml 同一口径）
        print("ERROR 缺源即拒出：fee_result.total 为空（工程库无 project_summary 汇总行或基数缺源），"
              "不出报表；本工程只能作缺源试算件", file=sys.stderr)
        con.close()
        return 2'''
assert old in s
s = s.replace(old, new, 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('cmd_report 缺源即拒出已加')
