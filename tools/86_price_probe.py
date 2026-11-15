# -*- coding: utf-8 -*-
"""探测材料价两级恢复的可行口径：编码/名称+单位 精确匹配覆盖率。"""
import csv, sqlite3, sys, re, collections
from pathlib import Path

SJ = Path(r"C:\Users\admin\Documents\deepseek-harness\default-workspace\sjms-re\out")
POOL = Path(r"D:\dsh\计价软件\out\换算与组价\material_swap_pool.csv")
GLD = Path(r"D:\dsh\计价软件\out\gld.sqlite")

con = sqlite3.connect(str(GLD))
con.row_factory = sqlite3.Row
print('--- gld.sqlite 表 ---')
for r in con.execute("select name from sqlite_master where type='table' order by name"):
    n = r['name']
    try:
        c = con.execute('select count(*) from "%s"' % n).fetchone()[0]
    except Exception:
        c = '?'
    print(' ', n, c)
    if 'material' in n.lower():
        print('    cols:', [d[1] for d in con.execute('PRAGMA table_info("%s")' % n)])

# 消耗量：编码→[(单价,单位,库,文件)]
xiao = collections.defaultdict(list)
for row in csv.DictReader(open(SJ / '消耗量.csv', encoding='utf-8-sig')):
    c = (row['材料编码'] or '').strip()
    if c:
        xiao[c].append((float(row['单价'] or 0), (row['单位'] or '').strip(), row['库'], row['文件']))
print('\n消耗量 材料编码数', len(xiao), '行',
      sum(len(v) for v in xiao.values()))

pric = collections.defaultdict(list)
for row in csv.DictReader(open(SJ / '材料价格库.csv', encoding='utf-8-sig')):
    c = (row['材料编码'] or '').strip()
    key = ((row['名称'] or '').strip(), (row['单位'] or '').strip())
    pric[key].append((float(row['价格'] or 0), row['文件'], row['库']))
print('材料价格库 名称+单位 键数', len(pric), '行', sum(len(v) for v in pric.values()), '编码数',
      len(set(r['材料编码'] for r in csv.DictReader(open(SJ / '材料价格库.csv', encoding='utf-8-sig')))))

pool = list(csv.DictReader(open(POOL, encoding='utf-8-sig')))
print('\nswap_pool 行', len(pool), '族', len(set(r['族名'] for r in pool)))
codes = set((r['成员编码'] or '').strip() for r in pool)
print('成员编码数', len(codes), '样例', list(codes)[:6])
hit_code = [c for c in codes if c in xiao]
print('编码精确命中 消耗量:', len(hit_code), '/', len(codes))
hit_ref = sum(1 for r in pool if ((r['成员名称'] or '').strip(), (r['价格单位'] or r['规格'] or '').strip()) in pric)
print('名称+单位 精确命中 材料价格库(按行):', hit_ref)
seq = collections.Counter(r['序列'] for r in pool)
print('序列分布:', dict(seq))
book = collections.Counter(r['书册'] for r in pool)
print('书册数', len(book), '样例', list(book.items())[:4])
