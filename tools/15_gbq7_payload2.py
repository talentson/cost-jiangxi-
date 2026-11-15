# -*- coding: utf-8 -*-
"""查 GBQ7 GSP 载荷：34..160 字节原貌 + 从尾部回扫 base64 后缀长度。"""
import os, io, base64, re

DST = r"D:\dsh\计价软件\out\GBQ7"
OUT = r"D:\dsh\计价软件\out"
FILES = ['GSPFiles/Bid.GSP', 'GSPFiles/BidEditorGBQ.GSP', 'GSPFiles/GBQ_4.GSP', 'GSPFiles/FuncData.GSP']

b64chars = set(b'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/=')

buf = io.StringIO()
for rel in FILES:
    p = os.path.join(DST, rel.replace('/', os.sep))
    b = open(p, 'rb').read()
    buf.write('\n######## %s  size=%d\n' % (rel, len(b)))
    buf.write('  bytes 34..170:\n')
    for i in range(34, min(len(b), 170), 16):
        c = b[i:i+16]
        buf.write('    %04X  %-47s  %s\n' % (i, ' '.join('%02X' % x for x in c),
                  ''.join(chr(x) if 32 <= x < 127 else '.' for x in c)))
    # 尾部 base64 后缀
    j = len(b)
    while j > 0 and b[j-1] in b64chars:
        j -= 1
    suffix = b[j:]
    buf.write('  base64 后缀: 起点=%d 长度=%d (%.1f%%)\n' % (j, len(suffix), 100.0*len(suffix)/len(b)))
    buf.write('  后缀头 64: %r\n' % suffix[:64])
    if suffix:
        try:
            raw = base64.b64decode(suffix + b'=' * (-len(suffix) % 4))
            buf.write('  base64 解码 %d 字节, 头 24: %s\n' % (len(raw), raw[:24].hex(' ')))
        except Exception as e:
            buf.write('  b64 解码失败 %r\n' % e)
    # 全文找 base64 块（长度>200 的）
    runs = [(m.start(), m.end()) for m in re.finditer(rb'[A-Za-z0-9+/=]{200,}', b)]
    buf.write('  长 base64 块 %d 个, 前3: %s\n' % (len(runs), runs[:3]))

txt = buf.getvalue()
open(os.path.join(OUT, 'gbq7_payload2.txt'), 'w', encoding='utf-8').write(txt)
print(txt)
