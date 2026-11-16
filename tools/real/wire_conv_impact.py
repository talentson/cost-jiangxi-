# -*- coding: utf-8 -*-
"""compute_fee 消费换算；apply-conv / revoke-conv 的 impact 改 recorded（可自算差额）。"""
p = r'tools\cli.py'
s = open(p, encoding='utf-8-sig').read()

# ① compute_fee：MISS 分支应用换算
old = '''                if cvs:
                    traces.append({"换算ID": ",".join(cvs), "源": "conversion_instance",
                                   "类型": "换算未应用", "对象": quota,
                                   "校验": "WARN 真实库取值不支持换算，本行按定额原值计价"})'''
new = '''                _cv_rows = _rule_convs(con, it.get("id"), quota)
                _tr, _n_applied = _apply_rule_convs(cons, _cv_rows)
                traces.extend(_tr)
                if _cv_rows and not _n_applied:
                    traces.append({"换算ID": "-", "源": "conversion_instance",
                                   "类型": "换算未生效", "对象": quota,
                                   "校验": "目标费用项不在该定额内，换算不适用（单价按原值）"})'''
assert old in s
s = s.replace(old, new, 1)

# ② engine.apply_conversions 只吃内置换算 ID（RULE 由真实库分支处理）
s = s.replace('''            cons, traces, checks, direct = engine.apply_conversions(quota, cvs, regime)''',
              '''            _demo_cvs = [c for c in (cvs or []) if c in engine.CONVERSIONS]
            cons, traces, checks, direct = engine.apply_conversions(quota, _demo_cvs, regime)''', 1)

# ③ apply-conv impact → recorded
old_imp = '''    _imp = _impact(row["code"], None, None, "n/a（换算未接入单价重算）", "unrecorded",
                   note="真实库换算尚未被 unit_price 消费：本次只落换算实例与系数，"
                        "金额影响待换算进入单价重算后才有依据")'''
new_imp = '''    _sub = con.execute("select content from boq_subitem where item_id=? and quota_code=?"
                       " order by id limit 1", (row["id"], a.quota)).fetchone()
    _content = _sub["content"] if _sub else None
    _qty = con.execute("select qty from boq_item where id=?", (row["id"],)).fetchone()["qty"]
    _new_id = con.execute("select max(id) from conversion_instance where item_id=?",
                          (row["id"],)).fetchone()[0]
    _comps = [(a.quota, _content)] if _content is not None else []
    _imp = _impact(row["code"],
                   _engine_amount_ex(con, row["id"], _qty, _comps, exclude_cv_id=_new_id),
                   _engine_amount_ex(con, row["id"], _qty, _comps),
                   "engine_recalc（换算系数 × 目标费用项后由 unit_price 计费）",
                   "recorded")'''
assert old_imp in s
s = s.replace(old_imp, new_imp, 1)

# ④ revoke-conv impact → recorded（撤销前后）
old_rv = '''        _code = con.execute("select code from boq_item where id=?",
                            (r["item_id"],)).fetchone()
        _imp = _impact(_code["code"] if _code else str(r["item_id"]), None, None,
                       "n/a（换算未接入单价重算）", "unrecorded",
                       note="撤销换算只改换算实例状态，金额影响需换算进入单价重算后才有依据")'''
new_rv = '''        _item = con.execute("select id,code,qty from boq_item where id=?",
                            (r["item_id"],)).fetchone()
        _sub = con.execute("select content from boq_subitem where item_id=? and quota_code=?"
                           " order by id limit 1", (r["item_id"], r["quota_code"])).fetchone()
        _comps = [(r["quota_code"], _sub["content"])] if _sub else []
        _imp = _impact(_item["code"] if _item else str(r["item_id"]),
                       _engine_amount_ex(con, r["item_id"], _item["qty"] if _item else None, _comps)
                       if _item else None,
                       _engine_amount_ex(con, r["item_id"], _item["qty"] if _item else None,
                                         _comps, exclude_cv_id=r["id"]) if _item else None,
                       "engine_recalc（撤销该换算后重算）", "recorded")'''
assert old_rv in s
s = s.replace(old_rv, new_rv, 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('compute_fee 消费换算；apply/revoke-conv impact=recorded')
