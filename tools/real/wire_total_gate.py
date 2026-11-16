# -*- coding: utf-8 -*-
"""② total_gate 接到 insert into fee_result 之前：FAIL 则不写库、exit 2。"""
p = r'tools\cli.py'
s = open(p, encoding='utf-8-sig').read()

anchor = "def cmd_fee(a):"
helper = '''def _load_total_gate():
    """加载 tools/qa/total_gate.py（防编造总造价门禁，测试侧维护，直接复用不复制）。"""
    spec = importlib.util.spec_from_file_location(
        "total_gate", os.path.join(WS, "tools", "qa", "total_gate.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


'''
assert anchor in s and '_load_total_gate' not in s
s = s.replace(anchor, helper + anchor, 1)

old = '''    payload = {"items": payload_items, "rows": r["rows"],'''
new = '''    gate_rows = [{"费用代号": row[0], "名称": row[1], "金额": row[2],
                  "source": "computed"} for row in r["rows"]]
    payload = {"items": payload_items, "rows": r["rows"],'''
assert old in s
s = s.replace(old, new, 1)

old_ins = '''    con.execute("insert into fee_result(regime,payload,total,created_at)"
                " values(?,?,?,datetime('now'))",
                (regime, json.dumps(payload, ensure_ascii=False),
                 (r["total"] if judged else None)))
    con.commit()
    con.close()'''
new_ins = '''    # 防编造门禁：insert 之前判，FAIL 不写库（库函数不接线等于没有门禁）
    gate = _load_total_gate().check({
        "rows": gate_rows,
        "total": str(r["total"]) if judged else None,
        "缺证清单": [{"名称": x} for x in r["缺源"]],
        "O": r["O"], "B": r["B"],
        "O_source": "computed", "B_source": "computed",
    })
    if gate["verdict"] != "PASS":
        print("TOTAL_GATE=FAIL 拒绝写 fee_result：")
        for f in gate["findings"]:
            print("  %-26s %s" % (f["code"], f["msg"]))
        con.close()
        return 2
    print("TOTAL_GATE=PASS（Σ明细=%s，total=%s）"
          % (gate["复算"]["Σ明细"], gate["复算"]["total"]))
    con.execute("insert into fee_result(regime,payload,total,created_at)"
                " values(?,?,?,datetime('now'))",
                (regime, json.dumps(payload, ensure_ascii=False),
                 (r["total"] if judged else None)))
    con.commit()
    con.close()'''
assert old_ins in s
s = s.replace(old_ins, new_ins, 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('total_gate 已接到 insert 之前')
