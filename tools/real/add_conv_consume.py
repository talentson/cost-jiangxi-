# -*- coding: utf-8 -*-
"""让真实库换算真正影响单价：取换算实例（RULE）→ 系数乘到目标费用项 → 仍由 unit_price 计取费。
   同时把 amount 计算抽成 _engine_amount_ex，供 impact 复用同一口径。"""
p = r'tools\cli.py'
s = open(p, encoding='utf-8-sig').read()

# ① _load 返回 id（换算按 item_id 取）
s = s.replace('''        items.append({"code": r["code"], "name": r["name"], "unit": r["unit"],''',
              '''        items.append({"id": r["id"], "code": r["code"], "name": r["name"], "unit": r["unit"],''', 1)

# ② 替换旧 _engine_amount，加换算应用助手
old_ea = s[s.index('def _engine_amount(qty, comps):'):s.index('def _impact(code, before, after, basis, source, note=None):')]
new_ea = '''def _rule_convs(con, item_id, quota, exclude_cv_id=None):
    """取该 (清单, 定额) 上生效的 RULE 换算；已撤销的不算。"""
    if "conversion_instance" not in _tables(con):
        return []
    rows = con.execute(
        "select id,rule_uid,rule_desc,target,coef from conversion_instance"
        " where item_id=? and quota_code=? and status<>'revoked' order by id",
        (item_id, quota)).fetchall()
    out = []
    for r in rows:
        if exclude_cv_id is not None and r["id"] == exclude_cv_id:
            continue
        if r["target"] and r["coef"]:
            out.append({"id": r["id"], "rule_uid": r["rule_uid"], "desc": r["rule_desc"],
                        "target": r["target"], "coef": str(r["coef"])})
    return out


def _apply_rule_convs(cons, convs):
    """换算系数乘到目标费用项（人工/材料/机械）。

    目标项在定额里不存在时**明确写「不适用」**，不是静默按原值计价
    （2026-11-16：上一版在真实库上完全不消费换算，用户点「用这条换算」单价不动）。
    """
    traces, applied = [], 0
    for cv in convs:
        hit = [c for c in cons if c["kind"] == cv["target"]]
        if not hit:
            traces.append({"换算ID": cv["id"], "源": "conversion_instance", "类型": "换算不适用",
                           "对象": cv["target"],
                           "校验": "该定额无 %s 项，换算不适用（不是静默按原值）" % cv["target"]})
            continue
        k = D(cv["coef"])
        for c in hit:
            before = c["price"]
            c["price"] = money(c["price"] * k)
            traces.append({"换算ID": cv["id"], "源": "conversion_instance", "类型": "系数换算",
                           "对象": "%s %s" % (c["kind"], c["name"]),
                           "前": str(before), "后": str(c["price"]), "系数": str(k),
                           "规则": cv["desc"], "校验": "目标费用项 × 系数"})
            applied += 1
    return traces, applied


def _engine_amount_ex(con, item_id, qty, comps, exclude_cv_id=None):
    """清单金额（引擎重算口径）：清单量 × Σ(子目含量 × 子目综合单价)，含生效换算。

    comps: [(quota_code, content), ...]；exclude_cv_id 用于算「换算前」。
    任一子目取不到定额价 → None（不猜、不当 0）。
    """
    if qty in (None, "") or not comps:
        return None
    total = D(0)
    for quota, content in comps:
        cons, _chk = quota_lib.consumption(str(quota))
        if cons is None:
            return None
        _tr, _n = _apply_rule_convs(cons, _rule_convs(con, item_id, str(quota), exclude_cv_id))
        up = engine.unit_price(cons, "2013")
        total += up["金额"] * D(str(content))
    try:
        return {"unit_price": str(money(total)), "amount": str(money(total * D(str(qty))))}
    except Exception:
        return None


'''
s = s.replace(old_ea, new_ea, 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('换算助手已加（_rule_convs / _apply_rule_convs / _engine_amount_ex）')
