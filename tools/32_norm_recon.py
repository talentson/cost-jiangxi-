# -*- coding: utf-8 -*-
"""P0-1 侦察：2017 房建装饰单册的 校验.html（权威条数）+ 子目/人材机/工作内容/标准换算 文件头。"""
import os, re, struct, io

BASE = r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2017序列定额\定额库\江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)\数据"
BASE04 = r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2004序列定额\定额库\江西省建筑装饰装修工程消耗量定额及统一基价表(2004)\数据"
OUT = r"D:\dsh\计价软件\out"

def hx(b, base=0, n=256):
    out = []
    for i in range(0, min(len(b), n), 16):
        c = b[i:i+16]
        out.append('%08X  %-47s  %s' % (base+i, ' '.join('%02X' % x for x in c),
                  ''.join(chr(x) if 32 <= x < 127 else '.' for x in c)))
    return '\n'.join(out)

def checks(p):
    b = open(p, 'rb').read().decode('gbk', 'replace')
    plain = re.sub(r'<[^>]+>', '\n', b)
    lines = [x.strip() for x in plain.split('\n') if x.strip()]
    # 只保留「标签 -> 值」结构：跳过 CSS
    return lines

buf = io.StringIO()
for tag, base in (('2017房建装饰', BASE), ('2004房建装饰', BASE04)):
    p = os.path.join(base, '校验.html')
    buf.write('\n\n######## %s 校验.html\n' % tag)
    if os.path.exists(p):
        ls = checks(p)
        # 去掉样式段
        start = 0
        for i, l in enumerate(ls):
            if l.startswith('基础数据') or l.startswith('数据分析报告'):
                start = i; break
        buf.write(' | '.join(ls[start:])[:3000] + '\n')
    else:
        buf.write('  MISSING\n')

for tag, base in (('2017房建装饰', BASE), ('2004房建装饰', BASE04)):
    for fn in ('子目索引.Index', '子目数据.dat', '人材机索引.Index', '人材机数据.dat',
               '工作内容.dat', '工作内容.Index', '标准换算索引.Index'):
        p = os.path.join(base, fn)
        if not os.path.exists(p):
            continue
        b = open(p, 'rb').read()
        buf.write('\n\n######## %s / %s  size=%d\n' % (tag, fn, len(b)))
        buf.write(hx(b, 0, 224) + '\n')
        if fn.endswith('.Index'):
            buf.write('  前 8 个 u32: %s\n' % [struct.unpack_from('<I', b, i*4)[0] for i in range(8)])
        if fn == '工作内容.dat':
            buf.write('  前 3 个 4 字节长度: %s\n' % [struct.unpack_from('<I', b, i*4)[0] for i in range(3)])

txt = buf.getvalue()
open(os.path.join(OUT, 'norm_recon.txt'), 'w', encoding='utf-8').write(txt)
print(txt[:9000])
