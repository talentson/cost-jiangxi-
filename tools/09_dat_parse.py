# -*- coding: utf-8 -*-
"""清单数据.dat 全量解析器（2013/2024/人防）。
假定记录文法：
  u8  len_unit | unit(GBK/ASCII)
  u32  len_rule | rule
  u16  a
  u32  b
  u32  n_feat
      n * (u32 feat_id | u8 len | text | u8 flag | u32 rel)
  u32  n_work
      n * (u32 work_id | u32 len | text)
"""
import os, struct, csv, sys

ROOT = r"D:\Program Files\Glodon\数据库30.0\江西\清单库"
OUT = r"D:\dsh\计价软件\out"
SETS = [
    ('2013', r"工程量清单项目计量规范(2013-江西)\数据", 3926),
    ('2024', r"工程量清单项目计量标准(2024-江西)\数据", 4207),
    ('人防2015', r"人民防空工程工程量清单计价规范(2015-江西)\数据", 1019),
]

def parse(path):
    d = open(path, 'rb').read()
    n = len(d)
    pos = 0
    recs = []
    errs = []
    while pos < n:
        start = pos
        try:
            ulen = d[pos]; pos += 1
            if not (1 <= ulen <= 30) or pos + ulen > n:
                errs.append(('unit_len', start, ulen)); break
            unit = d[pos:pos+ulen].decode('gbk'); pos += ulen
            rlen = struct.unpack_from('<I', d, pos)[0]; pos += 4
            if rlen > 4000 or pos + rlen > n:
                errs.append(('rule_len', start, rlen)); break
            rule = d[pos:pos+rlen].decode('gbk'); pos += rlen
            a, b = struct.unpack_from('<HI', d, pos); pos += 6
            nf = struct.unpack_from('<I', d, pos)[0]; pos += 4
            if nf > 200:
                errs.append(('n_feat', start, nf)); break
            feats = []
            for _ in range(nf):
                fid = struct.unpack_from('<I', d, pos)[0]; pos += 4
                fl = d[pos]; pos += 1
                ft = d[pos:pos+fl].decode('gbk'); pos += fl
                flag = d[pos]; pos += 1
                rel = struct.unpack_from('<I', d, pos)[0]; pos += 4
                feats.append((fid, ft, flag, rel))
            nw = struct.unpack_from('<I', d, pos)[0]; pos += 4
            if nw > 500:
                errs.append(('n_work', start, nw)); break
            works = []
            for _ in range(nw):
                wid = struct.unpack_from('<I', d, pos)[0]; pos += 4
                wl = struct.unpack_from('<I', d, pos)[0]; pos += 4
                wt = d[pos:pos+wl].decode('gbk'); pos += wl
                works.append((wid, wt))
            recs.append(dict(off=start, unit=unit, rule=rule, a=a, b=b,
                             feats=feats, works=works, end=pos))
        except Exception as e:
            errs.append(('exc', start, repr(e)))
            break
    return recs, pos, n, errs

allrows = []
for key, rel, expect in SETS:
    p = os.path.join(ROOT, rel, '清单数据.dat')
    recs, pos, n, errs = parse(p)
    print('\n== %s  size=%d  记录=%d  结束=%d/%d 余=%d  期望=%d'
          % (key, n, len(recs), pos, n, n-pos, expect))
    if errs:
        print('  首个错误:', errs[0])
        if 'start' in errs[0][1:2] or True:
            e = errs[0]
            st = e[1] if isinstance(e[1], int) else 0
            print('  错误处 hex: %s' % n and open(p,'rb').read()[max(0,st-24):st+40].hex(' '))
    if recs:
        for r in recs[:3]:
            print('   @%-7d unit=%-4s rule=%r feats=%s works=%s' % (
                r['off'], r['unit'], r['rule'][:28],
                [(f[0], f[1]) for f in r['feats']], [w[1] for w in r['works']]))
        print('   a 分布:', __import__('collections').Counter(r['a'] for r in recs).most_common(3))
        print('   b 分布:', __import__('collections').Counter(r['b'] for r in recs).most_common(3))
        print('   单位分布 top6:', __import__('collections').Counter(r['unit'] for r in recs).most_common(6))
        print('   特征条目总数:', sum(len(r['feats']) for r in recs),
              ' 工作内容条目总数:', sum(len(r['works']) for r in recs))
    for r in recs:
        r['lib'] = key
    allrows.extend(recs)

# 明细落盘
os.makedirs(OUT, exist_ok=True)
with open(os.path.join(OUT, '清单数据_明细.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f)
    w.writerow(['库', '序', '偏移', '单位', '计算规则', 'a', 'b', '特征', '工作内容'])
    for i, r in enumerate([x for x in allrows], 1):
        w.writerow([r['lib'], i, r['off'], r['unit'], r['rule'], r['a'], r['b'],
                    '|'.join('%d:%s' % (f0[0], f0[1]) for f0 in r['feats']),
                    '|'.join(w0[1] for w0 in r['works'])])
print('\n写 out/清单数据_明细.csv 共 %d 行' % len(allrows))
