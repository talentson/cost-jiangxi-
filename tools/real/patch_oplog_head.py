# -*- coding: utf-8 -*-
p = r'tools\cli.py'
s = open(p, encoding='utf-8-sig').read()

# ① _oplog 返回 log id
s = s.replace('''def _oplog(con, action, target, payload, result, operator=None):
    con.execute("insert into operation_log(ts,action,target,payload,result,operator)"
                " values(datetime('now'),?,?,?,?,?)",''',
'''def _op_json(**kw):
    """机器可读单行：界面 W3 解析 op 结果用（人读输出保持原样）。"""
    print("OP_JSON=" + json.dumps(kw, ensure_ascii=False, default=str))


def _oplog(con, action, target, payload, result, operator=None):
    """写操作日志，返回 log id（界面撤销要用它定位）。"""
    cur = con.execute("insert into operation_log(ts,action,target,payload,result,operator)"
                " values(datetime('now'),?,?,?,?,?)",''', 1)
# 补 return
s = s.replace('''                (action, target, json.dumps(payload, ensure_ascii=False)''',
              '''                (action, target, json.dumps(payload, ensure_ascii=False)''', 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('oplog 前段已改，需补 return cur.lastrowid')
