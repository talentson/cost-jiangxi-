# -*- coding: utf-8 -*-
"""检查 2024 差异清单质量（抽样）+ 相似度分层。"""
import csv, os, collections

D = r"D:\dsh\计价软件\out\std2024"

def rd(n):
    return list(csv.DictReader(open(os.path.join(D, n), encoding='utf-8-sig')))

u = rd('差异_计量单位修订.csv')
r = rd('差异_计算规则修订.csv')
nm = rd('差异_名称.csv')
print('单位修订候选 %d 条' % len(u))
for x in u[:12]:
    print('   %s %s %s -> %s (p%s)' % (x['编码'], x['项目名称'], x['2013单位'], x['2024_OCR单位'], x['出处页']))

b = collections.Counter()
for x in r:
    s = float(x['相似度'])
    b['<0.5' if s < 0.5 else ('0.5-0.7' if s < 0.7 else '0.7-0.85')] += 1
print('\n规则修订 %d 条，相似度分层: %s' % (len(r), dict(b)))
for x in sorted(r, key=lambda y: float(y['相似度']))[:3]:
    print('   %s %s 相似度%s\n      2013: %s\n      2024: %s' % (
        x['编码'], x['项目名称'], x['相似度'], x['2013规则'][:70],
        x['2024_OCR规则'][:70].replace('\n', ' / ')))

print('\n名称修订候选样例 10:')
for x in [y for y in nm if y['判定'] == '名称修订候选'][:10]:
    print('   %s 国标「%s」| 广联达「%s」 %s' % (x['编码'], x['国标_OCR名称'], x['广联达名称'], x['相似度']))
print('\nOCR空名称样例 6:')
for x in [y for y in nm if y['判定'] == 'OCR空'][:6]:
    print('   %s 广联达「%s」p%s' % (x['编码'], x['广联达名称'], x['出处页']))
