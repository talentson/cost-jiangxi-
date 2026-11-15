# -*- coding: utf-8 -*-
"""清单索引.Index 全量解析（按固定文法，允许序号跳号）。
文法：u32 seq | u8 l1 | code(l1) | u8 l2 | name(l2) | u16 b1 | u16 b2 | u8 12 | base64(12)
输出 out/清单索引.csv（三库合一）+ 统计
"""
import os, struct, csv, sys, base64
from collections import Counter

ROOT = r"D:\Program Files\Glodon\数据库30.0\江西\清单库"
OUT = r"D:\dsh\计价软件\out"
SETS = [
    ('2013', r"工程量清单项目计量规范(2013-江西)\数据", 3926),
    ('2024', r"工程量清单项目计量标准(2024-江西)\数据", 4207),
    ('人防2015', r"人民防空工程工程量清单计价规范(2015-江西)\数据", 1019),
]

def parse_index(path):
    d = open(path, 'rb').read()
    n = len(d)
    recs = []
    pos = 0
    errs = []
    while pos + 5 <= n:
        seq = struct.unpack_from('<I', d, pos)[0]
        p = pos + 4
        l1 = d[p]
        code = d[p+1:p+1+l1]
        q = p + 1 + l1
        if q >= n:
            break
        l2 = d[q]
        name = d[q+1:q+1+l2]
        r = q + 1 + l2
        if r + 17 > n:
            errs.append(('trunc', pos, len(d) - r))
            break
        b1 = d[r:r+2]
        b2 = d[r+2:r+4]
        l3 = d[r+4]
        b64 = d[r+5:r+5+l3]
        try:
            code_s = code.decode('gbk')
            name_s = name.decode('gbk')
        except Exception:
            errs.append(('gbk', pos, code.hex()))
            break
        if l3 != 12:
            errs.append(('l3', pos, r, l3, d[r:r+24].hex()))
            break
        recs.append(dict(seq=seq, off=pos, code=code_s, name=name_s,
                         b1='%02X%02X' % (b1[0], b1[1]),
                         b2='%02X%02X' % (b2[0], b2[1]),
                         b64=b64.decode('ascii')))
        pos = r + 5 + l3
    return recs, pos, n, errs

rows = []
for key, rel, expect in SETS:
    p = os.path.join(ROOT, rel, '清单索引.Index')
    recs, endpos, n, errs = parse_index(p)
    print('\n== %s  文件 %s  size=%d  解析 %d 条  结束于 %d/%d (余 %d 字节)  期望 %d'
          % (key, p, n, len(recs), endpos, n, n-endpos, expect))
    print('   errs:', errs[:3])
    if recs:
        print('   序号范围 %d..%d  跳号=%d' % (recs[0]['seq'], recs[-1]['seq'],
              (recs[-1]['seq']-recs[0]['seq']+1) - len(recs)))
        print('   b2 分布:', Counter(r['b2'] for r in recs).most_common(4))
        print('   b1 分布 top5:', Counter(r['b1'] for r in recs).most_common(5))
        print('   编码长度:', Counter(len(r['code']) for r in recs).most_common())
        print('   末5条:', [(r['seq'], r['code'], r['name']) for r in recs[-5:]])
    for r in recs:
        r['lib'] = key
    rows.extend(recs)

os.makedirs(OUT, exist_ok=True)
with open(os.path.join(OUT, '清单索引.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f)
    w.writerow(['库', '序号', '偏移', '清单编码', '清单名称', 'b1', 'b2', '值_b64'])
    for r in rows:
        w.writerow([r['lib'], r['seq'], r['off'], r['code'], r['name'], r['b1'], r['b2'], r['b64']])
print('\n写 out/清单索引.csv 共 %d 行' % len(rows))
