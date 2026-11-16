# -*- coding: utf-8 -*-
"""① impact 自洽：recorded 必须三件套齐全，缺一半就降级 unrecorded + reason_code。
   ② apply-conv 的 OP_JSON 带 impact（界面三态才有依据）。"""
p = r'tools\cli.py'
s = open(p, encoding='utf-8-sig').read()

old = '''    if source == "recorded" and before is not None and after is not None:
        try:
            d["delta_amount"] = str(money(D(after["amount"]) - D(before["amount"])))
        except Exception:
            d["source"] = "unrecorded"
            d["note"] = "前后值存在但无法相减（类型异常）"'''
new = '''    if source == "recorded":
        if before is None or after is None:
            # 自称 recorded 却缺一半，比 unrecorded 危险（2026-11-16 文书 #3）：
            # 读者以为记全了，实际前后不齐。一律降级并给原因码。
            d["source"] = "unrecorded"
            d["reason_code"] = reason_code or ("NO_BASE" if before is None else "NO_AFTER")
            d["note"] = note or ("改前金额取不到（%s）" % ("无改前组价/无基价"
                                                          if before is None else "改后不成立"))
        else:
            try:
                d["delta_amount"] = str(money(D(after["amount"]) - D(before["amount"])))
            except Exception:
                d["source"] = "unrecorded"
                d["reason_code"] = "UNKNOWN"
                d["note"] = "前后值存在但无法相减（类型异常）"'''
assert old in s
s = s.replace(old, new, 1)

s = s.replace('''    _op_json(ok=True, action="apply-conv", item=row["code"], item_id=row["id"],
             quota=a.quota, rule_uid=rule["rule_uid"], desc=rule["desc"],
             target=rule["target"], coef=rule["coef"], basis=basis,
             status="draft（待单价重算）", log_id=log_id)''',
'''    _op_json(ok=True, action="apply-conv", item=row["code"], item_id=row["id"],
             quota=a.quota, rule_uid=rule["rule_uid"], desc=rule["desc"],
             target=rule["target"], coef=rule["coef"], basis=basis,
             status="draft（待单价重算）", log_id=log_id,
             impact=_imp, reason_code=_imp.get("reason_code"),
             delta_amount=_imp.get("delta_amount"))''', 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('impact 自洽降级 + apply-conv 带 impact 完成')
