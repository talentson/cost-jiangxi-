# -*- coding: utf-8 -*-
"""清单指引库探针：内容指引.dat / 内容指引.Index / 查询内容指引.GSP / 指引库信息.TBL"""
import os, struct, io

ROOT = r"D:\Program Files\Glodon\数据库30.0\江西\清单库"
OUT = r"D:\dsh\计价软件\out"
DIRS = [
    ('2013-主', r"工程量清单项目计量规范(2013-江西)\指引库\江西13清单指引"),
    ('2013-06园林', r"工程量清单项目计量规范(2013-江西)\指引库\江西13清单指引-06园林"),
    ('2013-17序列', r"工程量清单项目计量规范(2013-江西)\指引库\江西13清单指引-17序列"),
    ('2024-17序列', r"工程量清单项目计量标准(2024-江西)\指引库\江西24清单指引-17序列"),
    ('人防2015', r"人民防空工程工程量清单计价规范(2015-江西)\指引库\江西人防清单2015"),
]

def hx(b, base=0, n=192):
    out = []
    for i in range(0, min(len(b), n), 16):
        c = b[i:i+16]
        out.append('%08X  %-47s  %s' % (base+i, ' '.join('%02X' % x for x in c),
                  ''.join(chr(x) if 32 <= x < 127 else '.' for x in c)))
    return '\n'.join(out)

buf = io.StringIO()
for key, rel in DIRS:
    d = os.path.join(ROOT, rel)
    buf.write('\n\n######## %s\n' % key)
    for fn in ('内容指引.Index', '内容指引.dat', '查询内容指引.GSP', '查询参数指引.GSP', '指引库信息.TBL'):
        p = os.path.join(d, fn)
        if not os.path.exists(p):
            buf.write('  MISSING %s\n' % fn); continue
        b = open(p, 'rb').read()
        buf.write('\n-- %s  size=%d\n' % (fn, len(b)))
        if fn.endswith('.GSP') or fn.endswith('.TBL'):
            head = b[:120]
            if head[:5] == b'<?xml' or head[:1] == b'<':
                buf.write(b[:900].decode('utf-8', 'replace') + '\n')
                continue
        buf.write(hx(b) + '\n')
        if fn == '内容指引.Index':
            buf.write('  u32 序列: %s\n' % [struct.unpack_from('<I', b, i*4)[0] for i in range(10)])

txt = buf.getvalue()
open(os.path.join(OUT, 'guide_probe.txt'), 'w', encoding='utf-8').write(txt)
print(txt[:8000])
