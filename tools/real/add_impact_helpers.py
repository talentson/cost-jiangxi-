# -*- coding: utf-8 -*-
"""实现 impact（Chief 2026-11-16 裁决：方案 A，写进 operation_log.payload，五个 action 全覆盖）。"""
p = r'tools\cli.py'
s = open(p, encoding='utf-8-sig').read()

anchor = 'def revoke_edit(con, kind, target_id=None, code=None):'
helper = '''def _engine_amount(qty, comps):
    """清单金额（引擎重算口径）：清单量 × Σ(子目含量 × 子目综合单价)。

    comps: [(quota_code, content), ...]。任一子目取不到定额价 → 返回 None（不猜、不当 0）。
    单价由 quota_lib（sjms 定额库）取基价、由 calc_boq_poc.unit_price 计取管理费/利润，
    与 compute_fee 同一口径，不另立一套。
    """
    if qty in (None, "") or not comps:
        return None
    total = D(0)
    for quota, content in comps:
        cons, _chk = quota_lib.consumption(str(quota))
        if cons is None:
            return None
        up = engine.unit_price(cons, "2013")
        total += up["金额"] * D(str(content))
    try:
        amount = money(total * D(str(qty)))
        unit = money(total)
        return {"unit_price": str(unit), "amount": str(amount)}
    except Exception:
        return None


def _impact(code, before, after, basis, source, note=None):
    """impact 块（schema 见组内裁决 2026-11-16）。

    source 只许 recorded / unrecorded；取不到前后值时必须 source=unrecorded、
    delta_amount=null，并打印一行说明为什么——不许用“重算两遍”顶替（那是推定值）。
    """
    d = {"scope": "boq_item", "code": code, "before": before, "after": after,
         "delta_amount": None, "basis": basis, "source": source}
    if source == "recorded" and before is not None and after is not None:
        try:
            d["delta_amount"] = str(money(D(after["amount"]) - D(before["amount"])))
        except Exception:
            d["source"] = "unrecorded"
            d["note"] = "前后值存在但无法相减（类型异常）"
    if note:
        d["note"] = note
    if d["source"] == "unrecorded":
        print("  IMPACT_UNRECORDED %s：%s" % (code, d.get("note") or "取不到前后金额"))
    return d


'''
assert anchor in s and '_engine_amount' not in s
s = s.replace(anchor, helper + anchor, 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('impact 助手已加（_engine_amount / _impact）')
