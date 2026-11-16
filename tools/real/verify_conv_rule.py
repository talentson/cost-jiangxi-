# -*- coding: utf-8 -*-
"""换算生效判据（细化版）：
   ① 目标费用项（人工）变化量 == X × (k − 1)          ← Chief 的公式对这一项成立
   ② 综合单价变化量 == Δ人工 + Δ管理费 + Δ利润 + Δ附加税  ← 2013 取费里这三项按人工计取
"""
import copy, importlib.util, sys
sys.path.insert(0, r'tools\engine')
B = r'D:\dsh\计价软件'
spec = importlib.util.spec_from_file_location('cli', B + r'\tools\cli.py')
m = importlib.util.module_from_spec(spec); sys.argv = ['cli']
spec.loader.exec_module(m)
con = m._db(B + r'\out\_验收\W3_impact')

cons0, _ = m.quota_lib.consumption('A6-29')
cons1 = copy.deepcopy(cons0)
tr, n = m._apply_rule_convs(cons1, m._rule_convs(con, 1, 'A6-29'))
con.close()

u0 = m.engine.unit_price(cons0, '2013')
u1 = m.engine.unit_price(cons1, '2013')
labor = [c for c in cons0 if c['kind'] == '人工'][0]['price']
k = m.D('1.5')
print('人工单价 前/后 = %s / %s' % (labor, [c for c in cons1 if c['kind']=='人工'][0]['price']))
print('综合单价 前/后 = %s / %s' % (u0['金额'], u1['金额']))
d_labor = u1['人工费'] - u0['人工费']
d_manage = u1['管理费'] - u0['管理费']
d_profit = u1['利润'] - u0['利润']
d_add = u1['附加税'] - u0['附加税']
d_total = u1['金额'] - u0['金额']
print('Δ人工=%s Δ管理费=%s Δ利润=%s Δ附加税=%s ｜ Δ综合单价=%s'
      % (d_labor, d_manage, d_profit, d_add, d_total))
expect_labor = m.money(labor * (k - 1))
print('\n① 目标费用项 Δ = X×(k−1)：实测 %s 期望 %s → %s'
      % (d_labor, expect_labor, 'PASS' if abs(d_labor - expect_labor) <= m.D('0.01') else 'FAIL'))
sum_parts = m.money(d_labor + d_manage + d_profit + d_add)
print('② ΔU = Σ各费用项增量：实测 %s 期望 %s → %s'
      % (d_total, sum_parts, 'PASS' if abs(d_total - sum_parts) <= m.D('0.01') else 'FAIL'))
print('   派生说明：管理费+利润+附加税 按人工计取，费率合计 %.2f%%'
      % (float((d_manage + d_profit + d_add) / d_labor * 100) if d_labor else 0))
