# -*- coding: utf-8 -*-
"""① 缺源去重；② total 为 None（B/O 有源但 B1 缺）也走 TOTAL_UNVERIFIED、exit 2。"""
p = r'tools\cli.py'
s = open(p, encoding='utf-8-sig').read()
s = s.replace('''             "、".join(r["缺源"]) or "无"))''',
              '''             "、".join(dict.fromkeys(r["缺源"])) or "无"))''', 1)

old = '''    if not judged:
        print("FEE_RESULT=TOTAL_UNVERIFIED 口径待核实：三级判定均无登记值，")
        print("  按组内契约不出总造价（fee_result.total=NULL）；表-04/XML 不得据此出件。")
        print("  Σ组成行=%s（与试算总造价一致，但口径未定故不采用）" % r["rows_sum"])
        return 2'''
new = '''    if not judged or r["total"] is None:
        why = ("口径待核实：三级判定均无登记值" if not judged
               else "基数缺源：%s" % "、".join(dict.fromkeys(r["缺源"])))
        print("FEE_RESULT=TOTAL_UNVERIFIED %s" % why)
        print("  按组内契约不出总造价（fee_result.total=NULL）；表-04/XML 不得据此出件。")
        if r["rows_sum"]:
            print("  Σ组成行=%s（口径已判定且组成项齐时才采用）" % r["rows_sum"])
        con.execute("insert into fee_result(regime,payload,total,created_at)"
                    " values(?,?,?,datetime('now'))",
                    (regime, json.dumps(payload, ensure_ascii=False, default=str), None))
        con.commit()
        con.close()
        return 2'''
assert old in s
s = s.replace(old, new, 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('total=None 也走 TOTAL_UNVERIFIED（写 NULL 并 exit 2）')

# 夹具补第三行 单价措施人工费
q = r'tools\real\make_w2_fixture.py'
t = open(q, encoding='utf-8-sig').read()
t = t.replace('''    [('单价措施项目清单计价合计', 12345.67, 'synthetic_fixture'),
     ('其他项目清单计价合计', 23456.78, 'synthetic_fixture')])''',
'''    [('单价措施项目清单计价合计', 12345.67, 'synthetic_fixture'),
     ('单价措施人工费', 3456.78, 'synthetic_fixture'),
     ('其他项目清单计价合计', 23456.78, 'synthetic_fixture')])''', 1)
t = t.replace("print('已插入合成汇总行：单价措施 12,345.67 ｜ 其他项目 23,456.78（src=synthetic_fixture）')",
              "print('已插入合成汇总行：单价措施 12,345.67 ｜ 单价措施人工 3,456.78 ｜ 其他项目 23,456.78')", 1)
t = t.replace('''chk('O_行/B_行 可回溯', bool(p['B_行'] or p['O_行']), '%s / %s' % (p['B_行'], p['O_行']))''',
'''chk('O_行/B_行/B1_行 可回溯', bool(p['B_行'] and p['O_行'] and p.get('B1_行')),
    '%s / %s / %s' % (p['O_行'], p['B_行'], p.get('B1_行')))
chk('B1 有源且=B 内的人工', p['sources'].get('单价措施人工') == '有源'
    and abs(float(p.get('B1') or 0) - 3456.78) <= 0.01, p.get('B1'))''', 1)
open(q, 'w', encoding='utf-8', newline='\n').write(t)
import ast; ast.parse(t); print('夹具补第三行 单价措施人工费 3,456.78')
