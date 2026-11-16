# -*- coding: utf-8 -*-
"""五个 action 全部写 impact（同事务内取前后值）。"""
p = r'tools\cli.py'
s = open(p, encoding='utf-8-sig').read()

# ① set-composition：before/after 用 engine 重算口径
s = s.replace('''    log_id = _oplog(con, "set-composition", row["code"],
           {"comps": comps, "detail": detail, "before": before},''',
'''    _qty = con.execute("select qty from boq_item where id=?", (row["id"],)).fetchone()["qty"]
    _imp = _impact(row["code"],
                   _engine_amount(_qty, [(b["quota"], b["content"]) for b in before]),
                   _engine_amount(_qty, comps),
                   "engine_recalc（quota_lib 基价 × 含量 × 清单量，与 compute_fee 同一口径）",
                   "recorded")
    log_id = _oplog(con, "set-composition", row["code"],
           {"comps": comps, "detail": detail, "before": before, "impact": _imp},''', 1)

# ② apply-conv：真实库换算尚未接入单价重算 → unrecorded 并说明
s = s.replace('''    log_id = _oplog(con, "apply-conv", row["code"],
           {"quota": a.quota, "rule_uid": rule["rule_uid"], "coef": rule["coef"],
            "target": rule["target"], "basis": basis},''',
'''    _imp = _impact(row["code"], None, None, "n/a（换算未接入单价重算）", "unrecorded",
                   note="真实库换算尚未被 unit_price 消费：本次只落换算实例与系数，"
                        "金额影响待换算进入单价重算后才有依据")
    log_id = _oplog(con, "apply-conv", row["code"],
           {"quota": a.quota, "rule_uid": rule["rule_uid"], "coef": rule["coef"],
            "target": rule["target"], "basis": basis, "impact": _imp},''', 1)

# ③ revoke-conv
s = s.replace('''        _oplog(con, "revoke-conv", str(r["item_id"]),
               {"id": r["id"], "quota": r["quota_code"], "rule_uid": r["rule_uid"],
                "coef": r["coef"]}, "revoked")''',
'''        _code = con.execute("select code from boq_item where id=?",
                            (r["item_id"],)).fetchone()
        _imp = _impact(_code["code"] if _code else str(r["item_id"]), None, None,
                       "n/a（换算未接入单价重算）", "unrecorded",
                       note="撤销换算只改换算实例状态，金额影响需换算进入单价重算后才有依据")
        _oplog(con, "revoke-conv", str(r["item_id"]),
               {"id": r["id"], "quota": r["quota_code"], "rule_uid": r["rule_uid"],
                "coef": r["coef"], "impact": _imp}, "revoked")''', 1)

# ④ revoke-composition：撤销后无子目 → after=None
s = s.replace('''        con.execute("delete from boq_subitem where item_id=?", (item["id"],))
        _oplog(con, "revoke-composition", item["code"], {"before": before}, "deleted")''',
'''        _qty = con.execute("select qty from boq_item where id=?", (item["id"],)).fetchone()["qty"]
        _imp = _impact(item["code"],
                       _engine_amount(_qty, [(b["quota_code"], b["content"]) for b in before]),
                       None,
                       "engine_recalc（撤销后无子目，after 不成立）", "unrecorded",
                       note="整条组价被删除：after 无子目可算，只记 before 供撤销前对照")
        con.execute("delete from boq_subitem where item_id=?", (item["id"],))
        _oplog(con, "revoke-composition", item["code"],
               {"before": before, "impact": _imp}, "deleted")''', 1)

# ⑤ replay-composition
s = s.replace('''        _oplog(con, "replay-composition", target, payload, "replayed from #%s" % op_id)''',
'''        _qty = con.execute("select qty from boq_item where id=?", (item["id"],)).fetchone()["qty"]
        _imp = _impact(target,
                       _engine_amount(_qty, [(x[0], x[1]) for x in payload.get("comps", [])]),
                       _engine_amount(_qty, [(q, c) for q, c in payload.get("comps", [])]),
                       "engine_recalc（重放前后同一组参数，差额应为 0）", "recorded")
        _oplog(con, "replay-composition", target,
               dict(payload, impact=_imp), "replayed from #%s" % op_id)''', 1)

# ⑥ replay-conv
s = s.replace('''        _oplog(con, "replay-conv", target, payload, "replayed from #%s" % op_id)''',
'''        _imp = _impact(target, None, None, "n/a（换算未接入单价重算）", "unrecorded",
                       note="重放换算同 apply-conv：仅落实例，金额影响待换算进入单价重算")
        _oplog(con, "replay-conv", target, dict(payload, impact=_imp),
               "replayed from #%s" % op_id)''', 1)

open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s)
print('六个 action 写入点已加 impact；含 impact 的 _oplog 调用数 =', s.count('impact=_imp') + s.count('"impact": _imp'))
