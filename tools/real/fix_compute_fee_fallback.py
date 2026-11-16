# -*- coding: utf-8 -*-
"""compute_fee：内置样例库 MISS 时回落到真实定额库（quota_lib），综合单价仍由 engine.unit_price 算。"""
p = r'tools\cli.py'
s = open(p, encoding='utf-8-sig').read()

s = s.replace('''import calc_boq_poc as engine  # noqa: E402
import direct_source  # noqa: E402''',
'''import calc_boq_poc as engine  # noqa: E402
import direct_source  # noqa: E402
import quota_lib  # noqa: E402''', 1)

old = '''            cons, traces, checks, direct = engine.apply_conversions(quota, cvs, regime)
            if checks.get("定额存在") == "MISS":
                unmatched.append({"清单": it["code"], "子目": quota})
                continue'''
new = '''            cons, traces, checks, direct = engine.apply_conversions(quota, cvs, regime)
            if checks.get("定额存在") == "MISS":
                # 内置样例库只有 11 个 DE 码；真实工程导入的定额码回落真实库（sjms_quota.quota，只读）。
                # 只做取价适配，综合单价仍由 engine.unit_price 计算，管理费/利润口径不复制。
                q_cons, q_checks = quota_lib.consumption(quota)
                if q_cons is None:
                    unmatched.append({"清单": it["code"], "子目": quota})
                    continue
                cons, checks = q_cons, q_checks
                traces = [{"换算ID": "-", "源": "sjms_quota.quota", "类型": "真实定额库·基价法取价",
                           "对象": quota, "定额名称": q_checks.get("定额名称"),
                           "定额单位": q_checks.get("定额单位"),
                           "规则": "基价=人工+材料+机械，按单位系数归一后由 unit_price 计取管理费/利润",
                           "来源": "out\\\\sjms_quota.sqlite", "校验": "三行拆分合计=基价"}]
                if cvs:
                    traces.append({"换算ID": ",".join(cvs), "源": "conversion_instance",
                                   "类型": "换算未应用", "对象": quota,
                                   "校验": "WARN 真实库取值不支持换算，本行按定额原值计价"})'''
assert old in s
s = s.replace(old, new, 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('compute_fee 回落已加，AST OK')
