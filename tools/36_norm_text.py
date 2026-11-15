# -*- coding: utf-8 -*-
"""P0-1 第 4 步：定额库文本层解析 + 条数校验。
A) 子目索引.Index 全量解析（u32 id | u8+编号 | u8+名称 | 4字节 | 0x0C + 12字符）
B) 子目数据.dat 首记录逐字节注解（找 单位/字段串 结构）
C) 工作内容.dat 解析（4 字节长度 + GBK），校验条数=校验.html「工作内容」
D) 人材机索引.Index 解析
"""
import os, io, re, struct
from collections import Counter

B17 = r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2017序列定额\定额库\江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)\数据"
B04 = r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2004序列定额\定额库\江西省建筑装饰装修工程消耗量定额及统一基价表(2004)\数据"
OUT = r"D:\dsh\计价软件\out"

def hx(b, base=0, n=256):
    o = []
    for i in range(0, min(len(b), n), 16):
        c = b[i:i+16]
        o.append('%08X  %-47s  %s' % (base+i, ' '.join('%02X' % x for x in c),
                 ''.join(chr(x) if 32 <= x < 127 else '.' for x in c)))
    return '\n'.join(o)

def gbk(b):
    return b.decode('gbk', 'replace')

def parse_index(path, has4=True):
    d = open(path, 'rb').read(); n = len(d); pos = 0; recs = []; errs = []
    while pos + 6 < n:
        rid = struct.unpack_from('<I', d, pos)[0]; p = pos + 4
        l1 = d[p]; code = d[p+1:p+1+l1]; q = p + 1 + l1
        if q >= n: break
        l2 = d[q]; name = d[q+1:q+1+l2]; r = q + 1 + l2
        if r + 17 > n: break
        x4 = d[r:r+4]; l3 = d[r+4]; tok = d[r+5:r+5+l3]
        if l3 != 12:
            errs.append(('l3', pos, l3)); break
        recs.append(dict(id=rid, off=pos, code=gbk(code), name=gbk(name), x4=x4.hex(), tok=tok.decode('ascii')))
        pos = r + 5 + l3
    return recs, pos, n, errs

buf = io.StringIO()
for tag, base, exp in (('2017房建装饰', B17, 3319), ('2004房建装饰', B04, 7494)):
    p = os.path.join(base, '子目索引.Index')
    recs, end, n, errs = parse_index(p)
    buf.write('\n===== %s 子目索引 size=%d 记录=%d 结束=%d/%d 期望子目数=%d\n'
              % (tag, n, len(recs), end, n, exp))
    buf.write('  errs=%s\n' % (errs[:2],))
    if recs:
        buf.write('  前3条: %s\n' % [(r['id'], r['code'], r['name'][:18], r['x4'], r['tok']) for r in recs[:3]])
        buf.write('  末条: %s\n' % ((recs[-1]['id'], recs[-1]['code'], recs[-1]['name']),))
        buf.write('  编号前缀分布 top8: %s\n' % Counter(r['code'].split('-')[0][:2] if '-' in r['code'] else r['code'][:2] for r in recs).most_common(8))
        buf.write('  id 是否连续: %s\n' % ('是' if all(recs[i]['id'] == recs[0]['id'] + i for i in range(len(recs))) else '否(有跳号)'))
    # 人材机索引
    pm = os.path.join(base, '人材机索引.Index')
    if os.path.exists(pm):
        rm, em, nm, errm = parse_index(pm)
        buf.write('  人材机索引: size=%d 记录=%d 结束=%d/%d 期望材料总数(含/去重)=分册校验见html\n' % (nm, len(rm), em, nm))
        buf.write('    前3条: %s\n' % [(r['id'], r['code'], r['name'], r['x4'], r['tok']) for r in rm[:3]])
        buf.write('    id 是否递增: %s\n' % ('是' if all(rm[i]['id'] < rm[i+1]['id'] for i in range(len(rm)-1)) else '否'))
    # 工作内容
    pw = os.path.join(base, '工作内容.dat')
    dw = open(pw, 'rb').read()
    pos = 0; works = []
    while pos + 4 <= len(dw):
        L = struct.unpack_from('<I', dw, pos)[0]
        if L == 0 or pos + 4 + L > len(dw):
            break
        works.append(gbk(dw[pos+4:pos+4+L])); pos += 4 + L
    buf.write('  工作内容.dat: size=%d 解析 %d 条 结束=%d/%d\n' % (len(dw), len(works), pos, len(dw)))
    buf.write('    前2条: %s\n' % [w[:40] for w in works[:2]])

# B) 子目数据.dat 首记录注解
b = open(os.path.join(B17, '子目数据.dat'), 'rb').read()
buf.write('\n===== 2017 子目数据.dat 前 640 字节\n')
buf.write(hx(b, 0, 640) + '\n')
buf.write('\n可读片段：\n')
for m in re.finditer(rb'[ -~]{3,}', b[:1200]):
    buf.write('  @%04X %r\n' % (m.start(), m.group().decode('latin-1')))
for m in re.finditer(rb'(?:[\xb0-\xf7][\xa1-\xfe]){2,}', b[:1200]):
    buf.write('  @%04X GBK %r\n' % (m.start(), gbk(m.group())))

txt = buf.getvalue()
open(os.path.join(OUT, 'norm_text_parse.txt'), 'w', encoding='utf-8').write(txt)
print(txt[:8000])
