# -*- coding: utf-8 -*-
"""清单索引.Index 解析：定位记录边界、拆字段、统计。"""
import os, struct, sys, io, base64

ROOT = r"D:\Program Files\Glodon\数据库30.0\江西\清单库"
OUT = r"D:\dsh\计价软件\out"
SETS = {
    '2013': r"工程量清单项目计量规范(2013-江西)\数据",
    '2024': r"工程量清单项目计量标准(2024-江西)\数据",
    '人防2015': r"人民工程工程量清单计价规范(2015-江西)\数据",
}
SETS['人防2015'] = r"人民防空工程工程量清单计价规范(2015-江西)\数据"

def gbk(b):
    return b.decode('gbk', 'replace')

def is_code(b):
    return len(b) in (9, 12) and all(48 <= c <= 57 for c in b)

def parse_index(path):
    data = open(path, 'rb').read()
    n = len(data)
    pos = 0
    recs = []
    seq = None
    while pos + 5 <= n:
        v = struct.unpack_from('<I', data, pos)[0]
        # 期望 seq 连续
        if seq is None:
            if v != 1:
                pos += 1
                continue
        elif v != seq + 1:
            pos += 1
            continue
        p = pos + 4
        if p >= n:
            break
        l1 = data[p]
        if not (1 < l1 < 40) or p + 1 + l1 > n:
            pos += 1
            continue
        code = data[p+1:p+1+l1]
        if not is_code(code):
            pos += 1
            continue
        q = p + 1 + l1
        l2 = data[q]
        if not (0 < l2 < 200) or q + 1 + l2 > n:
            pos += 1
            continue
        name = data[q+1:q+1+l2]
        # GBK 校验
        try:
            nm = name.decode('gbk')
        except Exception:
            pos += 1
            continue
        if not nm or '\ufffd' in nm:
            pos += 1
            continue
        recs.append({
            'seq': v, 'off': pos, 'code': gbk(code), 'name': nm,
            'tail_off': q + 1 + l2,
        })
        seq = v
        pos = q + 1 + l2
    return data, recs

buf = io.StringIO()
for key, rel in SETS.items():
    d = os.path.join(ROOT, rel)
    p = os.path.join(d, '清单索引.Index')
    data, recs = parse_index(p)
    buf.write('\n===== %s  %s  size=%d  记录=%d\n' % (key, rel, len(data), len(recs)))
    if not recs:
        continue
    # 记录尾部长度（到下一记录）
    lens = []
    for i, r in enumerate(recs):
        end = recs[i+1]['off'] if i+1 < len(recs) else len(data)
        lens.append(end - r['tail_off'])
    from collections import Counter
    buf.write('  尾部字节数分布: %s\n' % Counter(lens).most_common(6))
    for r, L in list(zip(recs, lens))[:6]:
        tail = data[r['tail_off']:r['tail_off']+L]
        buf.write('  #%-3d code=%-14s name=%-14s tail(%2d)=%s\n'
                  % (r['seq'], r['code'], r['name'], L, tail.hex(' ')))
        buf.write('         ascii=%r\n' % tail.decode('latin-1'))
    buf.write('  末记录: seq=%d code=%s tail_last=%d\n' % (recs[-1]['seq'], recs[-1]['code'], len(data)-recs[-1]['tail_off']))
    buf.write('  序号连续检查: %s\n' % ('OK' if all(recs[i]['seq']==i+1 for i in range(len(recs))) else 'FAIL'))
    buf.write('  编码长度分布: %s\n' % Counter(len(r['code']) for r in recs).most_common())

txt = buf.getvalue()
open(os.path.join(OUT, 'index_parse.txt'), 'w', encoding='utf-8').write(txt)
print(txt[:7000])
