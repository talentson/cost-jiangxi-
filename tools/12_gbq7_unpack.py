# -*- coding: utf-8 -*-
"""解包 GBQ7 模板工程（ZIP），逐条目输出大小/头 24 字节/判定（GSP-bin / XML / TEXT / ZIP）。"""
import zipfile, os, io

SRC = r"D:\Program Files\Glodon\GCCP\7.0-X64\Construction\Regions\JiangXi\GYS\模板工程_一般计税.GBQ7"
DST = r"D:\dsh\计价软件\out\GBQ7"
OUT = r"D:\dsh\计价软件\out"

z = zipfile.ZipFile(SRC)
dirs = set()
for name in z.namelist():
    parts = name.replace('\\', '/').split('/')
    for k in range(1, len(parts)):
        dirs.add('/'.join(parts[:k]))
os.makedirs(DST, exist_ok=True)
for dd in sorted(dirs, key=len):
    os.makedirs(os.path.join(DST, dd.replace('/', os.sep)), exist_ok=True)
for name in z.namelist():
    if name in dirs or name.endswith('/'):
        continue
    p = os.path.join(DST, name.replace('/', os.sep))
    with open(p, 'wb') as f:
        f.write(z.read(name))

def kind_of(b):
    if b[:4] == b'\x00\x00\x00\x01':
        ident = b[4:20]
        try:
            s = ident.decode('ascii')
            tag = s if all(32 <= ord(c) < 127 for c in s) else ident.hex()
        except Exception:
            tag = ident.hex()
        return 'GSP-bin ident=' + tag
    if b[:2] == b'PK':
        return 'ZIP-in-ZIP'
    if b[:5] == b'<?xml':
        return 'XML'
    if b[:1] in (b'{', b'['):
        return 'JSON'
    try:
        s = b[:64].decode('gbk')
        if s and all(ord(c) >= 32 or c in '\r\n\t' for c in s):
            return 'TEXT'
    except Exception:
        pass
    return 'other ' + b[:8].hex()

buf = io.StringIO()
buf.write('源: %s\n大小: %d\n\n' % (SRC, os.path.getsize(SRC)))
buf.write('%-30s %10s %10s %s\n' % ('条目', '原始', '压缩', '方法'))
for i in z.infolist():
    buf.write('%-30s %10d %10d %d\n' % (i.filename, i.file_size, i.compress_size, i.compress_type))
buf.write('\n== 逐条目头与判定 ==\n')
for i in z.infolist():
    if i.filename in dirs or i.filename.endswith('/'):
        continue
    p = os.path.join(DST, i.filename.replace('/', os.sep))
    b = open(p, 'rb').read()
    k = kind_of(b)
    buf.write('\n-- %s (%d bytes)\n   head: %s\n   kind: %s\n' % (i.filename, len(b), b[:32].hex(' '), k))
    if k in ('TEXT', 'JSON', 'XML'):
        buf.write('   内容: %r\n' % b[:800].decode('gbk', 'replace'))

txt = buf.getvalue()
open(os.path.join(OUT, 'gbq7_entries.txt'), 'w', encoding='utf-8').write(txt)
print(txt)
