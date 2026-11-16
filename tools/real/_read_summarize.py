# -*- coding: utf-8 -*-
src = open(r'tools\engine\calc_boq_poc.py', encoding='utf-8').read().splitlines()
print('== 常量区 140-160 ==')
for i in range(139, 160): print('%4d %s' % (i+1, src[i].rstrip()[:150]))
print('\n== summarize 385-425 ==')
for i in range(384, 425): print('%4d %s' % (i+1, src[i].rstrip()[:150]))
c = open(r'tools\cli.py', encoding='utf-8').read().splitlines()
print('\n== cli 里 summarize 调用与 fee_result 写库 ==')
for i, l in enumerate(c, 1):
    if 'summarize' in l or 'insert into fee_result' in l or 'fee_result' in l and ('insert' in l or 'update' in l):
        print('%4d %s' % (i, l.rstrip()[:150]))
