# -*- coding: utf-8 -*-
"""apply-conv：目标费用项不在该定额内 → NO_X_ITEM（不静默按原值，也不假装 recorded）。"""
p = r'tools\cli.py'
s = open(p, encoding='utf-8-sig').read()
old = '''    _imp = _impact(row["code"],
                   _engine_amount_ex(con, row["id"], _qty, _comps, exclude_cv_id=_new_id),
                   _engine_amount_ex(con, row["id"], _qty, _comps),
                   "engine_recalc（换算系数 × 目标费用项后由 unit_price 计费）",
                   "recorded")'''
new = '''    _cons_chk, _ = quota_lib.consumption(str(a.quota))
    _has_target = bool(_cons_chk) and any(c["kind"] == rule["target"] for c in _cons_chk)
    _b = _engine_amount_ex(con, row["id"], _qty, _comps, exclude_cv_id=_new_id)
    _a = _engine_amount_ex(con, row["id"], _qty, _comps)
    if not _has_target:
        _imp = _impact(row["code"], _b, _a,
                       "n/a（该定额无目标费用项，换算不适用）", "unrecorded",
                       note="该定额无 %s 项：换算不适用，单价按原值（不是记不到金额）"
                            % rule["target"],
                       reason_code="NO_X_ITEM")
    elif _b is None or _a is None:
        _imp = _impact(row["code"], _b, _a,
                       "engine_recalc（缺基价，无法算前后）", "unrecorded",
                       note="定额基价取不到：换算无法算前后金额",
                       reason_code="NO_BASE")
    else:
        _imp = _impact(row["code"], _b, _a,
                       "engine_recalc（换算系数 × 目标费用项后由 unit_price 计费）",
                       "recorded")'''
assert old in s
s = s.replace(old, new, 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('apply-conv 增加 NO_X_ITEM / NO_BASE 分支')
