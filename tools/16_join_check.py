# -*- coding: utf-8 -*-
"""索引↔清单数据.dat 合并与交叉对账（不落库，先看数）。"""
import os, struct, csv, io, sys
from collections import Counter, defaultdict

ROOT = r"D:\Program Files\Glodon\数据库30.0\江西\清单库"
SJMS = r"C:\Users\admin\Documents\deepseek-harness\default-workspace\sjms-re\out\清单库.csv"
OUT = r"D:\dsh\计价软件\out"
SETS = [
    ('2013', r"工程量清单项目计量规范(2013-江西)\数据", 3926, 14415),
    ('2024', r"工程量清单项目计量标准(2024-江西)\数据", 4207, 13722),
    ('人防2015', r"人民防空工程工程量清单计价规范(2015-江西)\数据", 1019, 3089),
]

def parse_index(path):
    d = open(path, 'rb').read(); n = len(d); pos = 0; recs = []
    while pos + 5 <= n:
        seq = struct.unpack_from('<I', d, pos)[0]; p = pos + 4
        l1 = d[p]; code = d[p+1:p+1+l1]; q = p + 1 + l1
        l2 = d[q]; name = d[q+1:q+1+l2]; r = q + 1 + l2
        b1 = d[r:r+2]; b2 = d[r+2:r+4]; l3 = d[r+4]; b64 = d[r+5:r+5+l3]
        if l3 != 12 or r + 17 > n:
            break
        recs.append(dict(seq=seq, code=code.decode('gbk'), name=name.decode('gbk'),
                         b1=b1.hex(), b2=b2.hex(), b64=b64.decode('ascii')))
        pos = r + 5 + l3
    return recs, pos, n

def parse_dat(path):
    d = open(path, 'rb').read(); n = len(d); pos = 0; recs = []
    while pos < n:
        ulen = d[pos]; pos += 1
        unit = d[pos:pos+ulen].decode('gbk'); pos += ulen
        rlen = struct.unpack_from('<I', d, pos)[0]; pos += 4
        rule = d[pos:pos+rlen].decode('gbk'); pos += rlen
        a, b = struct.unpack_from('<HI', d, pos); pos += 6
        nf = struct.unpack_from('<I', d, pos)[0]; pos += 4
        feats = []
        for _ in range(nf):
            fid = struct.unpack_from('<I', d, pos)[0]; pos += 4
            fl = d[pos]; pos += 1
            ft = d[pos:pos+fl].decode('gbk'); pos += fl
            flag = d[pos]; pos += 1
            rel = struct.unpack_from('<I', d, pos)[0]; pos += 4
            feats.append((fid, ft, flag, rel))
        nw = struct.unpack_from('<I', d, pos)[0]; pos += 4
        works = []
        for _ in range(nw):
            wid = struct.unpack_from('<I', d, pos)[0]; pos += 4
            wl = struct.unpack_from('<I', d, pos)[0]; pos += 4
            wt = d[pos:pos+wl].decode('gbk'); pos += wl
            works.append((wid, wt))
        recs.append(dict(unit=unit, rule=rule, a=a, b=b, feats=feats, works=works))
    return recs, pos, n

buf = io.StringIO()
joined = {}
for key, rel, exp_items, exp_rules in SETS:
    d = os.path.join(ROOT, rel)
    idx, iend, isz = parse_index(os.path.join(d, '清单索引.Index'))
    buf.write('\n===== %s  索引 %d 条 (到 EOF: %s)  基准 %d\n' % (key, len(idx), iend == isz, exp_items))
    dat = None
    if key != '2024':
        dat, dend, dsz = parse_dat(os.path.join(d, '清单数据.dat'))
        buf.write('      .dat %d 条 (到 EOF: %s)  基准 %d\n' % (len(dat), dend == dsz, exp_items))
        buf.write('      工作内容条目 %d  基准(规则数量) %d  %s\n'
                  % (sum(len(x['works']) for x in dat), exp_rules,
                     'OK' if sum(len(x['works']) for x in dat) == exp_rules else 'DIFF'))
        # 章 × 取费专业
        tab = defaultdict(Counter)
        for r, x in zip(idx, dat):
            tab[r['code'][:4]][x['b']] += 1
        multi = {k: v for k, v in tab.items() if len(v) > 1}
        buf.write('      编码章(前4位) %d 个; 一章多取费专业的 %d 个\n' % (len(tab), len(multi)))
        for k in list(sorted(tab))[:12]:
            buf.write('        %s -> %s\n' % (k, dict(tab[k])))
        if multi:
            buf.write('      多专业章示例: %s\n' % [(k, dict(v)) for k, v in list(multi.items())[:5]])
    joined[key] = (idx, dat)

# sjms 同编号单位对账
sj = {}
with open(SJMS, encoding='utf-8-sig') as f:
    for row in csv.DictReader(f):
        sj.setdefault(row['清单编码'], (row['名称'], row['单位']))
buf.write('\n===== 与 sjms 清单库（2008 版）同编号对账 =====\n')
for key in ('2013', '2024', '人防2015'):
    idx, dat = joined[key]
    if dat is None:
        buf.write('  %s: .dat 未解，无法对单位\n' % key); continue
    tot = hit = same_unit = same_name = 0
    diffs = []
    for r, x in zip(idx, dat):
        if r['code'] in sj:
            tot += 1
            nm, un = sj[r['code']]
            if un == x['unit']:
                same_unit += 1
            else:
                diffs.append((r['code'], nm, un, x['unit']))
            if nm == r['name']:
                same_name += 1
    buf.write('  %s: 同编号 %d 条; 单位一致 %d (%.1f%%); 名称完全一致 %d (%.1f%%)\n'
              % (key, tot, same_unit, 100.0*same_unit/max(1,tot), same_name, 100.0*same_name/max(1,tot)))
    for d0 in diffs[:10]:
        buf.write('     单位差异: %s sjms(名=%s,单位=%s) vs 广联达(单位=%s)\n' % d0)

txt = buf.getvalue()
open(os.path.join(OUT, 'join_check.txt'), 'w', encoding='utf-8').write(txt)
print(txt)
