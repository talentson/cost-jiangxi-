# -*- coding: utf-8 -*-
"""把 out\\gcs_export\\_汇总.json 转成对账表（CSV + Markdown），供报告直接引用。"""
import json, io, os, csv

OUT = r'D:\dsh\计价软件\out\gcs_export'
s = json.load(io.open(os.path.join(OUT, '_汇总.json'), encoding='utf-8'))
rows = []
for r in s:
    if 'error' in r:
        rows.append([r['file'], '', '', '', '', '解析异常', r['error'][:60]])
        continue
    checks = r['checks']
    okn = sum(1 for c in checks if c['ok'])
    status = '通过' if abs(r['total_diff']) <= 0.02 and r['rows'] > 0 else (
        '空表/无行' if r['rows'] == 0 and abs(r['fee_total']) <= 0.02 else '待核实')
    rows.append([r['file'], r['rows'], '%.2f' % r['total'], r['fee_match'] or '-',
                 '%.2f' % r['fee_total'], '%.2f' % r['total_diff'],
                 '%d/%d' % (okn, len(checks)), status])

with io.open(os.path.join(OUT, '_对账表.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f)
    w.writerow(['文件', '行数', 'Σ合价', '对账费用块', '块 直接+措施', '差', '块内匹配', '状态'])
    w.writerows(rows)

print('| 文件 | 行数 | Σ合价 | 对账费用块 | 块 直接+措施 | 差 | 状态 |')
print('|---|---|---|---|---|---|---|')
for r in rows:
    print('| %s | %s | %s | %s | %s | %s | %s |' % (r[0], r[1], r[2], r[3], r[4], r[5], (r[7] if len(r) > 7 else r[6])))
