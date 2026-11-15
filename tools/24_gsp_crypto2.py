# -*- coding: utf-8 -*-
"""B 轨第 2 步：扩大派生键空间（SHA1/SHA256 全键、ident+口令组合、zlib/XOR 顺序组合）。
并做「同结构文件差分」判定是否流密码/固定密钥。
"""
import os, zlib, hashlib, io, zipfile
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

ROOT = r"D:\Program Files\Glodon\数据库30.0\江西"
OUT = r"D:\dsh\计价软件\out"
SAMPLE = r"D:\dsh\计价软件\samples\GBQ样本\19#楼室外钢梯.GBQ4"

PASSWORDS = [b'', b'1234567812345678', b'12345678', b'grandsoft', b'Glodon', b'glodon',
             b'GlodonSoft', b'glodonservice', b'GLD', b'GSP', b'gsp']

def score(o):
    if not o:
        return 0
    h = o[:16]
    if h[:2] in (b'\x78\x9c', b'\x78\x01', b'\x78\xda'):
        return 100
    if h[:2] == b'PK':
        return 95
    if h[:5] == b'<?xml' or h[:9] == b'<GSPModel':
        return 90
    return int(sum(1 for c in o[:256] if 32 <= c < 127 or c in (9, 10, 13)) / 256 * 60)

def aes_dec(key, data, mode):
    try:
        c = Cipher(algorithms.AES(key), mode)
        d = c.decryptor()
        n = len(data) - len(data) % 16
        return d.update(data[:n]) + d.finalize()
    except Exception:
        return None

def candidates(ident):
    zero = b'\0' * 16
    seen = set(); out = []
    def add(k, tag):
        if k and len(k) in (16, 24, 32) and (k, tag.split(':')[0]) not in seen:
            seen.add((k, tag.split(':')[0])); out.append((k, tag))
    add(ident, 'ident')
    for p in PASSWORDS:
        for base, btag in ((ident, 'ident'), (b'1234567812345678', 'fixed16')):
            d = hashlib.sha256(base + p).digest()
            add(d, 'sha256(%s+%r)' % (btag, p.decode('latin-1')))
            add(hashlib.sha1(base + p).digest(), 'sha1(%s+%r)' % (btag, p.decode('latin-1')))
            add(hashlib.md5(base + p).digest(), 'md5(%s+%r)' % (btag, p.decode('latin-1')))
            add((base + p).ljust(16, b'\0')[:16], 'pad16(%s+%r)' % (btag, p.decode('latin-1')))
    add(hashlib.sha256(ident).digest(), 'sha256(ident)')
    add(hashlib.sha1(ident).digest()[:16], 'sha1(ident)[:16]')
    add(hashlib.md5(ident).digest() + hashlib.md5(ident).digest(), 'md5x2')
    return out

cases = []
for rel in (r"定额库\江西2017序列定额\费率文件_增值税.GSP",
            r"清单库\工程量清单项目计量规范(2013-江西)\数据\清单基本信息.GSP"):
    b = open(os.path.join(ROOT, rel), 'rb').read()
    cases.append((os.path.basename(rel), b[4:20], b[20:]))
z = zipfile.ZipFile(SAMPLE)
gb = z.read('GBQ.GSP')
cases.append(('GBQ4/GBQ.GSP', gb[4:20], gb[20:]))

buf = io.StringIO()
best_all = []
for name, ident, body in cases:
    buf.write('\n## %s  ident=%s  body=%d\n' % (name, ident.hex(), len(body)))
    zero = b'\0' * 16
    res = []
    for key, tag in candidates(ident):
        for mname, mode in (('ECB', modes.ECB()), ('CBC0', modes.CBC(zero)),
                            ('CBCiv', modes.CBC(ident))):
            o = aes_dec(key, body, mode)
            if o:
                res.append((score(o), 'AES-%d-%s %s' % (len(key)*8, mname, tag), o))
        # 先 XOR ident 再解压
        x = bytes(c ^ ident[i % 16] for i, c in enumerate(body[:65536]))
        try:
            o = zlib.decompress(x)
            res.append((100, 'XOR(ident)+zlib %s' % tag, o))
        except Exception:
            pass
    res.sort(key=lambda t: -t[0])
    for sc, desc, o in res[:4]:
        buf.write('   score=%3d  %-46s head=%s\n' % (sc, desc, o[:20].hex(' ')))
    best_all.append((res[0][0] if res else 0, name))

buf.write('\n== 结论 ==\n最高分: %s\n' % best_all)

# 同结构差分：增值税 vs 3.5（字节完全相同）、简易计税 vs 3.5
def diff(a, b):
    n = min(len(a), len(b))
    same = sum(1 for i in range(n) if a[i] == b[i])
    return same, n

p1 = os.path.join(ROOT, r"定额库\江西2017序列定额\费率文件_简易计税.GSP")
p2 = os.path.join(ROOT, r"定额库\江西2017序列定额\费率文件_简易计税_3.5.GSP")
a, b = open(p1, 'rb').read(), open(p2, 'rb').read()
same, n = diff(a[20:], b[20:])
buf.write('\n简易计税 vs _3.5: ident 相同=%s, body 相同字节 %d/%d (%.2f%%)\n'
          % (a[4:20] == b[4:20], same, n, 100.0*same/n))
buf.write('→ 若为固定密钥分组密码(CBC 同 IV)，差异应局限在少数 16 字节块；实测全流差异 → 表明先压缩/或密钥随内容变化\n')

txt = buf.getvalue()
open(os.path.join(OUT, 'gsp_crypto_try2.txt'), 'w', encoding='utf-8').write(txt)
print(txt)
