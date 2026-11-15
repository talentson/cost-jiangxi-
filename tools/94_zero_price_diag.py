# -*- coding: utf-8 -*-
"""统计 material_swap_pool 的零价/有价分布，核对 Chief 报的 3,202 / 14,201 / 2,107 / 10.2%。"""
import sqlite3

DB = r"D:\dsh\计价软件\out\gld.sqlite"
con = sqlite3.connect(DB)
con.row_factory = sqlite3.Row

print('== price_status 分布（null/zero/pos）==')
for r in con.execute("""select price_status, count(*) n,
        sum(case when price is null then 1 else 0 end) nulls,
        sum(case when price = 0 then 1 else 0 end) zeros,
        sum(case when price > 0 then 1 else 0 end) pos
        from material_swap_pool group by 1 order by n desc"""):
    print('  %-30s n=%6d null=%5d zero=%5d pos=%5d' % (r[0], r[1], r[2], r[3], r[4]))

print('\n总计 %d' % con.execute('select count(*) from material_swap_pool').fetchone()[0])
print('price>0 %d' % con.execute('select count(*) from material_swap_pool where price>0').fetchone()[0])
print('price=0 %d' % con.execute('select count(*) from material_swap_pool where price=0').fetchone()[0])
print('price is null %d' % con.execute('select count(*) from material_swap_pool where price is null').fetchone()[0])

print('\n零价样例:')
for r in con.execute("""select family, member_code, member_name, price, price_unit, price_source,
                               price_status, series from material_swap_pool where price = 0 limit 8"""):
    print('  ', dict(r))

print('\n有价-编码精确里 price=0 的样例:')
for r in con.execute("""select family, member_name, price, price_source, price_status from material_swap_pool
                        where price = 0 and price_status like '%精确%' limit 6"""):
    print('  ', dict(r))

# 族级/序列级可用率（price>0）
print('\n按序列 price>0:')
for r in con.execute("""select series, count(*) n, sum(case when price>0 then 1 else 0 end) p
                        from material_swap_pool group by 1"""):
    print('  %-22s %6d  %6d  %.1f%%' % (r[0], r[1], r[2], 100.0 * r[2] / r[1]))

fam = {}
for r in con.execute('select family, price from material_swap_pool'):
    d = fam.setdefault(r[0], [0, 0])
    d[0] += 1
    if r[1] and float(r[1]) > 0:
        d[1] += 1
full = sum(1 for n, p in fam.values() if n >= 2 and p == n)
print('\n族 %d；全族 price>0 %d' % (len(fam), full))
con.close()
