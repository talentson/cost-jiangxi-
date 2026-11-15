# -*- coding: utf-8 -*-
"""B 轨第 2 步：GSP 00000001 容器 有界密码学试验。
假设：头 4 字节 00000001 = 魔数，紧随 16 字节 = 密钥/口令（费率文件里就是 ASCII '1234567812345678'）。
对 body（偏移 20 起）逐一试 AES-128/192/256 (ECB/CBC, IV=0 或 =头16字节)、MD5/SHA256 派生键、
DES/3DES、RC4、XOR，评分标准：是否出现 zlib(78 9C/78 01/78 DA) / PK / '<?xml' / '<GSPModel' / 高可打印率。
"""
import os, zlib, hashlib, io, struct

ROOT = r"D:\Program Files\Glodon\数据库30.0\江西"
OUT = r"D:\dsh\计价软件\out"
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

TARGETS = [
    r"定额库\江西2017序列定额\费率文件_增值税.GSP",
    r"定额库\江西2017序列定额\税改文件.GSP",
    r"清单库\工程量清单项目计量规范(2013-江西)\数据\清单基本信息.GSP",
    r"清单库\工程量清单项目计量规范(2013-江西)\GCLBQData.GSP",
]
SAMPLE = r"D:\dsh\计价软件\samples\GBQ样本\19#楼室外钢梯.GBQ4"

def score(out):
    if not out:
        return 0
    head = out[:16]
    if head[:2] in (b'\x78\x9c', b'\x78\x01', b'\x78\xda'):
        return 100
    if head[:2] == b'PK':
        return 95
    if head[:5] == b'<?xml' or head[:9] == b'<GSPModel' or head[:5] == b'<GSPM':
        return 90
    printable = sum(1 for c in out[:256] if 32 <= c < 127 or c in (9, 10, 13))
    return int(printable / 256 * 60)

def aes_dec(key, data, mode, iv=b'\0'*16):
    try:
        alg = algorithms.AES(key)
    except Exception:
        return None
    try:
        c = Cipher(alg, mode)
        d = c.decryptor()
        n = len(data) - len(data) % 16
        return d.update(data[:n]) + d.finalize()
    except Exception:
        return None

def rc4(key, data):
    S = list(range(256)); j = 0
    for i in range(256):
        j = (j + S[i] + key[i % len(key)]) & 255
        S[i], S[j] = S[j], S[i]
    out = bytearray(len(data)); i = j = 0
    for k, ch in enumerate(data):
        i = (i + 1) & 255
        j = (j + S[i]) & 255
        S[i], S[j] = S[j], S[i]
        out[k] = ch ^ S[(S[i] + S[j]) & 255]
    return bytes(out)

def des_dec(key, data, mode):
    try:
        c = Cipher(algorithms.TripleDES(key), mode)
        d = c.decryptor()
        n = len(data) - len(data) % 8
        return d.update(data[:n]) + d.finalize()
    except Exception:
        return None

def try_all(label, blob, ident):
    results = []
    zero = b'\0' * 16
    keys = {
        'ident16': ident,
        'ident_md5_16': hashlib.md5(ident).digest(),
        'ident_md5hex': hashlib.md5(ident).hexdigest().encode()[:16],
        'ident_sha256_16': hashlib.sha256(ident).digest()[:16],
        'ascii_key': b'1234567812345678',
        'zero16': zero,
    }
    for kname, key in keys.items():
        for ksz in (16, 24, 32):
            if len(key) < ksz:
                continue
            k = key[:ksz]
            for mname, mode in (('ECB', modes.ECB()), ('CBC0', modes.CBC(zero)),
                                ('CBCiv', modes.CBC(ident if len(ident) == 16 else zero))):
                o = aes_dec(k, blob, mode)
                if o:
                    results.append((score(o), 'AES-%d-%s key=%s' % (ksz*8, mname, kname), o))
        # 3DES
        for ksz in (8, 16, 24):
            if len(key) < ksz:
                continue
            for mname, mode in (('ECB', modes.ECB()), ('CBC', modes.CBC(b'\0'*8))):
                o = des_dec(key[:ksz], blob, mode)
                if o:
                    results.append((score(o), '3DES-%d-%s key=%s' % (ksz*8, mname, kname), o))
        o = rc4(key, blob)
        results.append((score(o), 'RC4 key=%s' % kname, o))
        # 简单 XOR
        o = bytes(c ^ key[i % len(key)] for i, c in enumerate(blob[:4096]))
        results.append((score(o), 'XOR key=%s' % kname, o))
    results.sort(key=lambda x: -x[0])
    return results[:5]

buf = io.StringIO()
cases = []
for rel in TARGETS:
    p = os.path.join(ROOT, rel)
    b = open(p, 'rb').read()
    cases.append((os.path.basename(rel), b[4:20], b[20:]))
# GBQ4 的 GBQ.GSP
import zipfile
z = zipfile.ZipFile(SAMPLE)
gb = z.read('GBQ.GSP')
cases.append(('GBQ4/GBQ.GSP', gb[4:20], gb[20:]))

for name, ident, body in cases:
    buf.write('\n## %s  ident=%s  body=%d\n' % (name, ident.hex(), len(body)))
    for sc, desc, out in try_all(name, body, ident):
        buf.write('   score=%3d  %-38s  head=%s\n' % (sc, desc, out[:24].hex(' ')))

txt = buf.getvalue()
open(os.path.join(OUT, 'gsp_crypto_try.txt'), 'w', encoding='utf-8').write(txt)
print(txt)
