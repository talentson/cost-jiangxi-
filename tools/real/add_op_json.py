# -*- coding: utf-8 -*-
"""补 _oplog 返回 log_id；三条编辑命令输出 OP_JSON（含 before/after/log_id）。"""
p = r'tools\cli.py'
s = open(p, encoding='utf-8-sig').read()

s = s.replace('''                 operator or os.environ.get("JXJIA_OPERATOR")
                 or os.environ.get("USERNAME") or "local"))
''',
'''                 operator or os.environ.get("JXJIA_OPERATOR")
                 or os.environ.get("USERNAME") or "local"))
    return cur.lastrowid
''', 1)

# set-composition：记录 before/after
s = s.replace('''    comps = _parse_comps(a.comps)
    con.execute("delete from boq_subitem where item_id=?", (row["id"],))''',
'''    comps = _parse_comps(a.comps)
    before = [{"quota": r[0], "content": str(r[1])} for r in con.execute(
        "select quota_code,content from boq_subitem where item_id=? order by id", (row["id"],))]
    con.execute("delete from boq_subitem where item_id=?", (row["id"],))''', 1)
s = s.replace('''    _oplog(con, "set-composition", row["code"],
           {"comps": comps, "detail": detail},''',
'''    log_id = _oplog(con, "set-composition", row["code"],
           {"comps": comps, "detail": detail, "before": before},''', 1)
s = s.replace('''    print("OK set-composition item=%s comps=%d REAL=%d SRC/PENDING=%d project_price_grade=%s"''',
'''    _op_json(ok=True, action="set-composition", item=row["code"], item_id=row["id"],
             before=before, after=comps, detail=detail, real=n_real,
             pending=n_pending, project_price_grade=proj_grade, log_id=log_id)
    print("OK set-composition item=%s comps=%d REAL=%d SRC/PENDING=%d project_price_grade=%s"''', 1)

# apply-conv：成功与两类失败都给 OP_JSON
s = s.replace('''        print("NO_STD_CONV：%s" % res.get("note", "该定额无直连标准换算"))
        print("  （仍可手工换算，但须留 basis_file）")
        return 4''',
'''        print("NO_STD_CONV：%s" % res.get("note", "该定额无直连标准换算"))
        print("  （仍可手工换算，但须留 basis_file）")
        _op_json(ok=False, action="apply-conv", item=row["code"], quota=a.quota,
                 reason="NO_STD_CONV", note=res.get("note", ""))
        con.close()
        return 4''', 1)
s = s.replace('''        print("未找到 rule_uid=%s（可用：%s）"
              % (a.rule_uid, "; ".join(r["rule_uid"] for r in res["rules"])))
        return 4''',
'''        print("未找到 rule_uid=%s（可用：%s）"
              % (a.rule_uid, "; ".join(r["rule_uid"] for r in res["rules"])))
        _op_json(ok=False, action="apply-conv", item=row["code"], quota=a.quota,
                 reason="RULE_NOT_FOUND", rule_uid=a.rule_uid,
                 available=[r["rule_uid"] for r in res["rules"]])
        con.close()
        return 4''', 1)
s = s.replace('''    _oplog(con, "apply-conv", row["code"],
           {"quota": a.quota, "rule_uid": rule["rule_uid"], "coef": rule["coef"],
            "target": rule["target"], "basis": basis},
           "draft（待单价重算）")''',
'''    log_id = _oplog(con, "apply-conv", row["code"],
           {"quota": a.quota, "rule_uid": rule["rule_uid"], "coef": rule["coef"],
            "target": rule["target"], "basis": basis},
           "draft（待单价重算）")''', 1)
s = s.replace('''    print("OK apply-conv item=%s quota=%s rule=%s 系数=%s 状态=draft（待单价重算）"
          % (row["code"], a.quota, rule["desc"], rule["coef"]))''',
'''    _op_json(ok=True, action="apply-conv", item=row["code"], item_id=row["id"],
             quota=a.quota, rule_uid=rule["rule_uid"], desc=rule["desc"],
             target=rule["target"], coef=rule["coef"], basis=basis,
             status="draft（待单价重算）", log_id=log_id)
    print("OK apply-conv item=%s quota=%s rule=%s 系数=%s 状态=draft（待单价重算）"
          % (row["code"], a.quota, rule["desc"], rule["coef"]))''', 1)

# revoke
s = s.replace('''    ok, msg = revoke_edit(con, a.kind, a.id, a.code)
    con.close()
    print(("OK " if ok else "FAIL ") + msg)''',
'''    ok, msg = revoke_edit(con, a.kind, a.id, a.code)
    con.close()
    _op_json(ok=ok, action="revoke-edit", kind=a.kind, id=a.id, code=a.code, msg=msg)
    print(("OK " if ok else "FAIL ") + msg)''', 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('三条编辑命令已加 OP_JSON；_oplog 返回 log_id')
