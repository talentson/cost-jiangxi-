# -*- coding: utf-8 -*-
"""独立复算石屑 10 本，再整组替换 expected_after_unfreeze（旧组标作废保留）。
口径：价差单价 = price/(1+tax) - budget_price；tax 读池行；金额=单价差×qty，全精度单价、2位金额。
"""
import json, os
B = r'D:\dsh\计价软件'
books = json.load(open(os.path.join(B, r'out\reports\表05_全量.json'), encoding='utf-8'))

# 池行税率（只读 info_price.sqlite）
import sqlite3
db = sqlite3.connect(os.path.join(B, r'out\信息价\info_price.sqlite'))
row = db.execute("select id,price,tax,unit,page,city from info_price where id=148821").fetchone()
db.close()
print('池行:', row)
pid, price, tax, unit, page, city = row
rate = {'3%': 0.03, '13%': 0.13, '9%': 0.09, '1%': 0.01}.get(str(tax).strip())
duty = float(price) / (1 + rate)
print('price=%s tax=%s → 除税=%.6f' % (price, tax, duty))

det, tot = [], 0.0
for bk in books:
    pj = str(bk.get('工程') or '')
    for x in (bk.get('行') or []):
        if str(x.get('name') or '').strip() != '石屑':
            continue
        bp = float(x.get('budget_price')); q = float(x.get('qty') or 0)
        dp = duty - bp
        amt = round(dp * q, 2)
        tot += amt
        det.append((pj, bp, q, round(dp, 4), amt, x.get('status'), x.get('info_scope')))
for d in det:
    print('  %-16s 基期 %7.2f qty %12.4f 单价差 %8.4f Δ %+12.2f  现状态=%s scope=%s' % d)
print('独立复算合计 = %+.2f  （%d 本）' % (tot, len(det)))

# 整组替换
p = os.path.join(B, r'out\reports\表05_批次标记.json')
d = json.load(open(p, encoding='utf-8'))
st = d['批次状态']
old = st.get('expected_after_unfreeze')
if old:
    st.setdefault('作废预登记', []).append({
        '理由': '基数错用 market_price 且税率统一按 13%（石屑实为 3%）',
        '内容': old,
    })
st['expected_after_unfreeze'] = {
    'basis': "价差单价 = price/(1+tax) − budget_price；tax 读行内 tax 字段，不得统一 13%；金额 = 单价差(全精度) × qty，只对金额取 2 位",
    'basis_evidence': '反推表-05 现有 8 行：铁件(综合) 7.11−4.85=2.26、砂子 262.14−63.08=199.06、电 0.58−0.87=−0.29、水 3.03−3.27=−0.24 全部相等；market_price 不在价差列',
    'CITY_total': 11055742.03,
    'CITY_total_rule': '不进不出：13 本合计必须仍为 11,055,742.03（读分口径 CITY_市本级）',
    'PROVINCE_delta_by_book': {k: v for k, v in
        [(x[0], x[4]) for x in det]},
    'PROVINCE_delta_total': round(tot, 2),
    'PROVINCE_wutong': {'before': -5.29, 'after': round(-5.29 + dict((x[0], x[4]) for x in det).get('白改黑-梧桐大道附属', 0.0), 2),
                        'delta': dict((x[0], x[4]) for x in det).get('白改黑-梧桐大道附属', 0.0)},
    'PROVINCE_note': '石屑 id=148821 price=142.0 tax=3% → 除税 137.864078，单价差 69.934078；从「归属不符·非景德镇口径」改判「可算·进 PROVINCE」',
    'PROVINCE_zero_books_rule': '龙井路 0.00 属正常：石屑 qty=0（无用量·不计），不是漏算',
    'rounding_check': '合盛 单价差 69.9341×1798.1846=125,754.38；文书沙箱用截两位 137.86 得 125,747.05，差 7.33 属取整位置不同。滨江同理 84,329.41 vs 84,324.49，差 4.92。预登记以全精度为准',
    'no_amount_status_changes': ['生石灰 12 行 → 省价单位不符（待核实）：不改金额', '草袋 滨江 → 省价单位不符（待核实）：不改金额'],
    'dual_check': 'CITY 未变 且 PROVINCE 按上表变化，两者同时成立才算解冻通过；只绿六条判据不足以判定',
    'false_pass_modes': [
        '六条全绿 + CITY 未变 + PROVINCE 未变 → SCOPE_BLOCK_IDS 未删或判定仍挂在别处',
        'PROVINCE 变了 + CITY 也变 → 连带改了别的（石屑只该动 PROVINCE）',
        'PROVINCE 只变了 7 万多 → 预登记基数错（市场价），不是数据错',
    ],
}
json.dump(d, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('替换完成；作废组已保留 %d 条' % len(st.get('作废预登记') or []))
