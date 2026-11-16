# -*- coding: utf-8 -*-
"""修 info_price.city_quarantine 的隔离恒等式：
   ① 分项补 city_unknown / non_material（漏 98 与 22）
   ② 缺字段不再静默跳过，给 UNVERIFIED 标记并告警；strict=True 或缺字段且已现分项和不等时 raise
   ③ 真不等一律 raise
"""
p = r'tools\engine\info_price.py'
s = open(p, encoding='utf-8-sig').read()

old_sig = '''def city_quarantine(period):
    """隔离参数（逐期取 JSON），返回 dict：
    rows / pct / hard_error / unit_wrong / seq_shift / no_reason / inferred。
    `rows` 是**全期全城市**的隔离总量（不是本表价源池的不可用行数）；缺字段给 None，不猜。
    """'''
new_sig = '''# 隔离分项（互斥求和项，2026-11-16）：city_unknown 与非材料此前被漏在断言外
# （旧表 245+271+37+4+98=655 本来闭合，就因为漏了 city_unknown）。note_misread 是
# 独立标注列、可与任一类重叠，**不入和**，只作披露。
QUARANTINE_PARTS = ("hard_error", "unit_missing", "unit_wrong", "seq_shift",
                    "city_unknown", "no_reason", "non_material")


def city_quarantine(period, strict=False):
    """隔离参数（逐期取 JSON），返回 dict：
    rows / pct / hard_error / unit_wrong / seq_shift / no_reason / city_unknown /
    non_material / inferred，另附 identity（隔离分项恒等式结论）。
    `rows` 是**全期全城市**的隔离总量（不是本表价源池的不可用行数）；缺字段给 None，不猜。

    identity.status：
      PASS        全部互斥项齐全且 sum == rows
      UNVERIFIED  有互斥项缺字段（缺字段当未闭合，不当 0）；strict=True 时升级为 raise
      （sum != rows 一律 raise，不返回 FAIL 状态——对不上就是错，不给它一个“状态”蒙混）
    """'''
assert old_sig in s
s = s.replace(old_sig, new_sig, 1)

old_tail = '''    # 分项必须互斥且加总等于隔离总数（v3 口径 HARD > UNIT_MISSING > UNIT_WRONG >
    # SEQ_SHIFT > NO_REASON）。对不上直接 raise——静默会出现「分项和 ≠ 总数」的错报告。
    parts = [q.get(k) for k in ("hard_error", "unit_missing", "unit_wrong",
                               "seq_shift", "no_reason")]
    if q["rows"] is not None and all(p is not None for p in parts):
        if sum(parts) != q["rows"]:
            raise ValueError("%s 隔离分项之和 %d ≠ quarantined_rows %d（分项须互斥）"
                             % (period, sum(parts), q["rows"]))
    return q'''
new_tail = '''    # 分项必须互斥且加总等于隔离总数。**缺字段不得静默跳过**（2026-11-16 修）：
    # 旧写法 `if rows and all(p is not None)` 在 no_reason=None 时整段失效，
    # 于是「分项和 ≠ 总数」既没报错也没记录，属于关着的断言，不是通过的断言。
    present = {k: q.get(k) for k in QUARANTINE_PARTS}
    missing = [k for k, v in present.items() if v is None]
    total = sum(v for v in present.values() if v is not None)
    diff = None if q["rows"] is None else total - q["rows"]
    if missing:
        msg = ("%s 隔离分项缺字段 [%s]，已现分项和 %s（quarantined_rows=%s，差 %s）；"
               "缺字段按未闭合处理，不得当 0"
               % (period, ", ".join(missing), total, q["rows"], diff))
        if strict or diff not in (None, 0):
            raise ValueError(msg)
        print("WARN 隔离恒等式 UNVERIFIED：" + msg, file=sys.stderr)
        status = "UNVERIFIED"
    else:
        if diff != 0:
            raise ValueError("%s 隔离分项之和 %d ≠ quarantined_rows %d（分项须互斥：%s）"
                             % (period, total, q["rows"], "+".join(QUARANTINE_PARTS)))
        status = "PASS"
    q["identity"] = {"status": status, "sum": total, "rows": q["rows"], "diff": diff,
                     "missing": missing, "parts": present}
    return q'''
assert old_tail in s
s = s.replace(old_tail, new_tail, 1)

# 补 non_material 取值
old_q = '''        "inferred": e.get("inferred_unit_rows"),'''
new_q = '''        "inferred": e.get("inferred_unit_rows"),
        "non_material": e.get("non_material_rows"),'''
assert old_q in s
s = s.replace(old_q, new_q, 1)

open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s)
print('info_price.py 修改完成，AST OK')
print('含 QUARANTINE_PARTS:', 'QUARANTINE_PARTS' in s, '｜ 含 identity:', '"identity"' in s)
