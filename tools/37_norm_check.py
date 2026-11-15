# -*- coding: utf-8 -*-
"""P0-1 第 5 步：子目索引/人材机索引 质量校验 + 导出 CSV。
校验：编号唯一性、名称非空、4 字节字段分布、与 校验.html 的对账表。
"""
import os, csv, struct, io
from collections import Counter

B17 = r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2017序列定额\定额库\江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)\数据"
B04 = r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2004序列定额\定额库\江西省建筑装饰装修工程消耗量定额及统一基价表(2004)\数据"
OUT = r"D:\dsh\计价软件\out"

def gbk(b): return b.decode('gbk', 'replace')

def parse_index(path):
    d = open(path, 'rb').read(); n = len(d); pos = 0; recs = []
    while pos + 6 < n:
        rid = struct.unpack_from('<I', d, pos)[0]; p = pos + 4
        l1 = d[p]; code = d[p+1:p+1+l1]; q = p + 1 + l1
        if q >= n: break
        l2 = d[q]; name = d[q+1:q+1+l2]; r = q + 1 + l2
        if r + 17 > n: break
        x4 = d[r:r+4]; l3 = d[r+4]; tok = d[r+5:r+5+l3]
        if l3 != 12: break
        recs.append(dict(id=rid, off=pos, code=gbk(code), name=gbk(name), x4=x4.hex(), tok=tok.decode('ascii')))
        pos = r + 5 + l3
    return recs, pos, n

buf = io.StringIO()
out_rows = []
summary = []
for tag, base, exp_item, exp_mat in (('gld2017', B17, 3319, 4077), ('gld2004', B04, 7494, 7667)):
    for kind, fn, exp in (('子目', '子目索引.Index', exp_item), ('人材机', '人材机索引.Index', exp_mat)):
        recs, end, n = parse_index(os.path.join(base, fn))
        codes = [r['code'] for r in recs]
        dup = [c for c, k in Counter(codes).items() if k > 1]
        empty = sum(1 for r in recs if not r['name'].strip())
        bad = sum(1 for r in recs if '\ufffd' in r['name'])
        buf.write('\n== %s %s ==\n' % (tag, kind))
        buf.write('  文件 %s size=%d 解析 %d 条 结束=%d/%d\n' % (fn, n, len(recs), end, n))
        buf.write('  编号去重 %d, 重复编号 %d 个; 空名 %d; 乱码名 %d\n' % (len(set(codes)), len(dup), empty, bad))
        buf.write('  编号样例: %s\n' % codes[:6])
        buf.write('  4 字节字段 top4: %s\n' % Counter(r['x4'] for r in recs).most_common(4))
        buf.write('  与 校验.html 对账: 解析 %d vs 基准 %d -> %s\n'
                  % (len(recs), exp, '相等' if len(recs) == exp else '差 %+d' % (len(recs) - exp)))
        summary.append((tag, kind, fn, len(recs), exp, len(set(codes)), len(dup)))
        for r in recs:
            out_rows.append([tag, kind, r['id'], r['code'], r['name'], r['x4'], r['tok'], r['off']])

txt = buf.getvalue()
open(os.path.join(OUT, 'norm_index_check.txt'), 'w', encoding='utf-8').write(txt)
with open(os.path.join(OUT, '定额索引_gld两项.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f)
    w.writerow(['版本标记', '类别', '内部ID', '编号', '名称', '4字节字段', '未解8字节', '索引偏移'])
    w.writerows(out_rows)
print(txt)
print('导出 out\\定额索引_gld两项.csv 共 %d 行' % len(out_rows))

# 与 sjms 2004 编号对账（用 sjms 定额库.csv 的编号集合）
SJ = r"C:\Users\admin\Documents\deepseek-harness\default-workspace\sjms-re\out\定额库.csv"
if os.path.exists(SJ):
    codes = set()
    with open(SJ, encoding='utf-8-sig') as f:
        rd = csv.DictReader(f)
        for row in rd:
            for k in row:
                if '编号' in k or k in ('code', '定额编号'):
                    codes.add((row[k] or '').strip())
    recs, _, _ = parse_index(os.path.join(B04, '子目索引.Index'))
    gc = set(r['code'] for r in recs)
    hit = len(gc & codes)
    print('sjms 2004 编号集合 %d，广联达2004 子目编号 %d，交集 %d (%.1f%%)'
          % (len(codes), len(gc), hit, 100.0*hit/max(1, len(gc))))
    sample = list(gc & codes)[:8]
    print('交集样例:', sample)
