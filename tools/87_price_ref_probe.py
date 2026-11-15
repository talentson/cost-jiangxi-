# -*- coding: utf-8 -*-
"""price_ref 可行性：名称精确匹配 + 价格库文件名日期 + 单位一致性。"""
import csv, collections, re
from pathlib import Path

SJ = Path(r"C:\Users\admin\Documents\deepseek-harness\default-workspace\sjms-re\out")
POOL = Path(r"D:\dsh\计价软件\out\换算与组价\material_swap_pool.csv")

pool = list(csv.DictReader(open(POOL, encoding='utf-8-sig')))
print('pool 行', len(pool), '价格单位非空', sum(1 for r in pool if (r['价格单位'] or '').strip()),
      '规格非空', sum(1 for r in pool if (r['规格'] or '').strip()))

# 价格库：名称 → 单位集合 / (名称,单位) → [(价,文件)]
by_name = collections.defaultdict(set)
by_key = collections.defaultdict(list)
for row in csv.DictReader(open(SJ / '材料价格库.csv', encoding='utf-8-sig')):
    nm = (row['名称'] or '').strip(); un = (row['单位'] or '').strip()
    price = float(row['价格'] or 0)
    f = row['文件']
    by_name[nm].add(un)
    by_key[(nm, un)].append((price, f))

dates = collections.Counter()
for (nm, un), v in by_key.items():
    for p, f in v:
        m = re.search(r'\[([^\]]+)\]', f or '')
        dates[m.group(1) if m else '无日期'] += 1
print('价格库文件日期标签数', len(dates), '样例', list(dates.items())[:6])

# 唯一名称（单一单位）数量
uniq = sum(1 for n, us in by_name.items() if len(us) == 1)
print('价格库名称数', len(by_name), '其中单一名', uniq)

names_pool = set((r['成员名称'] or '').strip() for r in pool)
hit = names_pool & set(by_name)
print('成员名称精确命中价格库名称:', len(hit), '/', len(names_pool))
# 命中且价格库该名唯一单位
hit1 = [n for n in hit if len(by_name[n]) == 1]
print('  其中价格库单位唯一:', len(hit1))
# 按行
rows_hit = sum(1 for r in pool if (r['成员名称'] or '').strip() in hit1)
print('  按行可填:', rows_hit, '/', len(pool))
# 命中名称但单位不唯一 → 需单位消歧，list 前 5
multi = [n for n in hit if len(by_name[n]) > 1][:6]
print('  单位不唯一样例:', [(n, sorted(by_name[n])[:3]) for n in multi])
