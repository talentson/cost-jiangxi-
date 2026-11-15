# -*- coding: utf-8 -*-
"""诊断：打印若干记录的原行，检查表号/单位/名称抽取问题。"""
import os, re, csv

OUT = r"D:\dsh\计价软件\out\std2024"
OCR = r"D:\dsh\计价软件\standards\ocr2024\房屋建筑与装饰工程工程量计算标准-GBT50854-2024.ocr.txt"

# 1) 表标题实际形态
txt = open(OCR, encoding='utf-8').read()
hits = re.findall(r'.{0,6}表\s*[A-R].{0,40}', txt)
print('表标题样例 12 个:')
for h in hits[:12]:
    print('   ', repr(h))

# 2) 单位行实际形态
print('\n含 m2/m3 的原始行样例 20 个:')
n = 0
for ln in txt.split('\n'):
    if re.search(r'(?<![0-9A-Za-z])(m2|m3|m²|m³|㎡)(?![0-9A-Za-z])', ln):
        print('   ', repr(ln[:60]))
        n += 1
        if n >= 20:
            break

# 3) 抽出来的记录里，单位缺失且名称与广联达不一致的例子
rows = list(csv.DictReader(open(os.path.join(OUT, 'GBT50854_清单项目.csv'), encoding='utf-8-sig')))
bad = [r for r in rows if not r['计量单位_OCR']][:6]
print('\n单位缺失样例 6 个（编码/名称/规则前60）:')
for r in bad:
    print('  %s | %s | %s' % (r['项目编码9位'], r['项目名称'], (r['工程量计算规则_原文'] or '')[:60].replace('\n', ' / ')))
