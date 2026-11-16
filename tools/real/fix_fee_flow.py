# -*- coding: utf-8 -*-
"""修 cmd_fee 控制流：先判「出不出数」，再只写一次库、只关一次连接（原先是 close 后又 insert）。"""
p = r'tools\cli.py'
s = open(p, encoding='utf-8-sig').read()
old = '''    con.execute("insert into fee_result(regime,payload,total,created_at)"
                " values(?,?,?,datetime('now'))",
                (regime, json.dumps(payload, ensure_ascii=False, default=str),
                 (r["total"] if judged else None)))
    con.commit()
    con.close()
    if not judged or r["total"] is None:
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
        return 2
    print("OK fee regime=%s total=%s（Σ组成行=%s）" % (regime, r["total"], r["rows_sum"]))
    return 0'''
new = '''    emit = bool(judged) and r["total"] is not None      # 出不出数，只在这一处判定
    con.execute("insert into fee_result(regime,payload,total,created_at)"
                " values(?,?,?,datetime('now'))",
                (regime, json.dumps(payload, ensure_ascii=False, default=str),
                 (str(r["total"]) if emit else None)))
    con.commit()
    con.close()
    if not emit:
        why = ("口径待核实：三级判定均无登记值" if not judged
               else "基数缺源：%s" % "、".join(dict.fromkeys(r["缺源"])))
        print("FEE_RESULT=TOTAL_UNVERIFIED %s" % why)
        print("  按组内契约不出总造价（fee_result.total=NULL）；表-04/XML 不得据此出件。")
        if r["rows_sum"]:
            print("  Σ组成行=%s（口径已判定且组成项齐时才采用）" % r["rows_sum"])
        return 2
    print("OK fee regime=%s total=%s（Σ组成行=%s）" % (regime, r["total"], r["rows_sum"]))
    return 0'''
assert old in s
s = s.replace(old, new, 1)
# rows 里 None 打印成「缺源·不出数」，不要印字面 None
s = s.replace('''        print("  %-4s %-32s %14s" % (row[0], row[1], row[2]))''',
              '''        print("  %-4s %-32s %14s" % (row[0], row[1],
              row[2] if row[2] is not None else "缺源·不出数"))''', 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('cmd_fee 控制流已修：只写一次、只关一次；None 印「缺源·不出数」')
