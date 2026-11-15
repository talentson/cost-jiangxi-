# -*- coding: utf-8 -*-
"""2017 码本前置取证：2004 广联达 子目数据.dat 单条记录结构 vs sjms 同名定额消耗量。

目标：判断 token 与「含量/单价」能否按位置对齐（决定码本能否建）。
"""
import os, re, struct

LIB = r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2004序列定额\定额库\江西省建筑装饰装修工程消耗量定额及统一基价表(2004)\数据"
SJ = r"C:\Users\admin\Documents\deepseek-harness\default-workspace\sjms-re\out"


def parse_index(p):
    d = open(p, 'rb').read()
    pos, recs = 0, []
    while pos + 5 <= len(d):
        sid = struct.unpack_from('<I', d, pos)[0]
        q = pos + 4
        l1 = d[q]
        if not (1 <= l1 <= 40):
            break
        code = d[q + 1:q + 1 + l1].decode('gbk', 'replace')
        q2 = q + 1 + l1
        l2 = d[q2]
        if not (1 <= l2 <= 200):
            break
        name = d[q2 + 1:q2 + 1 + l2].decode('gbk', 'replace')
        r = q2 + 1 + l2
        l3 = d[r + 4] if r + 4 < len(d) else -1
        if l3 != 12:
            break
        recs.append((sid, code, name, pos))
        pos = r + 5 + l3
    return recs


idx = parse_index(os.path.join(LIB, '子目索引.Index'))
print('子目 %d 条，前 5:' % len(idx), idx[:5])
dat = open(os.path.join(LIB, '子目数据.dat'), 'rb').read()
print('dat', len(dat))

for sid, code, name, off in idx[:2]:
    print('\n===== 定额 %s %s (sid=%d, 索引偏移=%d)' % (code, name[:20], sid, off))
    # 记录从 dat 的哪个偏移开始？索引里的「4字节字段」可能是数据偏移
    seg = dat[:800]
    print('  dat 头 800 字节顺序解析:')
    pos = 0
    items = []
    while pos < len(seg) and len(items) < 30:
        ln = seg[pos]
        if 1 <= ln <= 80:
            try:
                t = seg[pos + 1:pos + 1 + ln].decode('gbk')
                if all(ord(c) >= 32 for c in t):
                    items.append(('S', t)); pos += 1 + ln; continue
            except Exception:
                pass
        items.append(('B%02X' % seg[pos], '')); pos += 1
    print('   ', items)
    break

# sjms 侧同名定额消耗量
import csv
target = None
for r in csv.DictReader(open(os.path.join(SJ, '消耗量.csv'), encoding='utf-8-sig')):
    if r['库'] == 'zs2005' and r['定额编号'] == idx[0][1]:
        target = r
        break
print('\nsjms 首条匹配:', target is not None)
if target:
    rows = [r for r in csv.DictReader(open(os.path.join(SJ, '消耗量.csv'), encoding='utf-8-sig'))
            if r['库'] == 'zs2005' and r['文件'] == target['文件'] and r['定额编号'] == target['定额编号']]
    for r in rows[:12]:
        print('   ', r['材料编码'], r['名称'][:16], r['单位'], '数量', r['数量'], '单价', r['单价'], '合价', r['合价'])
    print('   行数', len(rows))
