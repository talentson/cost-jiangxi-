# -*- coding: utf-8 -*-
"""验证 std_conv.rec_id 高位标志假设：rec_id & 0xFFFFFF 是否对应 norm_item.rec_id（同书册）。"""
import sqlite3, collections

con = sqlite3.connect(r"D:\dsh\计价软件\out\gld.sqlite")
con.row_factory = sqlite3.Row
rules = [dict(r) for r in con.execute('SELECT series,book,rec_id FROM conversion_rule')]
print('conversion_rule %d 条' % len(rules))
ids = collections.defaultdict(set)
for r in con.execute('SELECT series,book,rec_id FROM norm_item'):
    ids[(r['series'], r['book'])].add(r['rec_id'])

for mask in (0xFFFFFF, 0xFFFF, 0xFFFFFFF, 0x7FFFFFF):
    tot = hit = 0
    for r in rules:
        key = (r['series'], r['book'])
        if key not in ids:
            continue
        tot += 1
        if (r['rec_id'] & mask) in ids[key]:
            hit += 1
    print('mask 0x%-8X  可比 %5d  命中 %5d  (%.1f%%)' % (mask, tot, hit, 100.0*hit/max(1, tot)))

# 看掩码后的分布
m = collections.Counter()
for r in rules:
    m[r['rec_id'] & 0xFFFFFF] += 1
print('\n掩码后 rec_id 去重 %d 个，top10: %s' % (len(m), m.most_common(10)))
# 高位分布
hi = collections.Counter(r['rec_id'] >> 24 for r in rules)
print('高 8 位分布:', dict(hi))
