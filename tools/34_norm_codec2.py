# -*- coding: utf-8 -*-
"""P0-1 第 2 步：用「库自身的 16 字节标识 / 库ID / 库名」派生候选密钥，验证 8 字节块是否为其加密。
判定：正确密钥下，本册最高频记号解密应得 int64 = -1（FF×8）或 0；且整体「合理值」比例应高。
"""
import os, re, io, struct, base64, math, hashlib
from collections import Counter
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
import warnings; warnings.filterwarnings('ignore')

DLLDATA = r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2017序列定额\定额库\江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)\数据"
OUT = r"D:\dsh\计价软件\out"

TOK = re.compile(rb'[A-Za-z0-9+/]{11}=')

def gather(paths):
    c = Counter()
    for p in paths:
        if os.path.exists(p):
            c.update(TOK.findall(open(p, 'rb').read()))
    return c

# 2017 房建装饰 与 2004 房建装饰 两册对照
sets = {
    '2017房建装饰': gather([os.path.join(DLLDATA, f) for f in
                        ('子目索引.Index', '人材机索引.Index', '子目数据.dat', '人材机数据.dat')]),
}
D04 = r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2004序列定额\定额库\江西省建筑装饰装修工程消耗量定额及统一基价表(2004)\数据"
sets['2004房建装饰'] = gather([os.path.join(D04, f) for f in
                          ('子目索引.Index', '人材机索引.Index', '子目数据.dat', '人材机数据.dat')])

# 各册 GSP 头 16 字节标识
idents = {
    '2017房建装饰': bytes.fromhex('a29917b1bc89ebaab443ca513e3c8567'),
    '2004房建装饰': bytes.fromhex('2cadaebf6660546b53b6fc52a857fd3a'),
}

def b64_8(tok):
    raw = base64.b64decode(tok)
    return raw if len(raw) == 8 else None

def sane(raw):
    v = struct.unpack('<q', raw)[0]
    if v in (-1, 0): return 100
    if 1 <= v <= 10**7: return 90
    if -10**7 <= v < 0: return 60
    d = struct.unpack('<d', raw)[0]
    if math.isfinite(d) and 1e-9 < abs(d) < 10**9:
        return 70 if abs(d*100 - round(d*100)) < 1e-6 else 40
    return 0

def des_dec(key, data, mode='ECB'):
    try:
        c = Cipher(algorithms.TripleDES(key), modes.ECB() if mode == 'ECB' else modes.CBC(b'\0'*8))
        d = c.decryptor(); return d.update(data) + d.finalize()
    except Exception:
        return None

buf = io.StringIO()
for lib, cnt in sets.items():
    top = [t for t, n in cnt.most_common(40)]
    ident = idents[lib]
    libid = '2595' if lib.startswith('2017') else '919'
    cands = {
        'ident[0:8]': ident[:8], 'ident[8:16]': ident[8:],
        'ident_rev[0:8]': ident[::-1][:8],
        'ident_hex[0:8]': ident.hex().encode()[:8],
        'libid_pad': libid.encode().ljust(8, b'\0'),
        'libid_rep': (libid.encode()*8)[:8],
        'md5(ident)[:8]': hashlib.md5(ident).digest()[:8],
        'sha1(ident)[:8]': hashlib.sha1(ident).digest()[:8],
        'sha256(ident)[:8]': hashlib.sha256(ident).digest()[:8],
        'md5(libid)[:8]': hashlib.md5(libid.encode()).digest()[:8],
        'md5(库名)[:8]': hashlib.md5('江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)'.encode()).digest()[:8] if lib.startswith('2017') else hashlib.md5('江西省建筑装饰装修工程消耗量定额及统一基价表(2004)'.encode()).digest()[:8],
    }
    buf.write('\n## %s  记号去重 %d  top1=%s x%d\n' % (lib, len(cnt), top[0].decode(), cnt[top[0]]))
    best = []
    for tag, key in cands.items():
        # 1) DES 解密
        for ksz in (8, 16, 24):
            kk = (key * 3)[:ksz]
            scores = [sane(o) for t in top for o in [des_dec(kk, b64_8(t))] if o]
            if scores:
                best.append((sum(scores)/len(scores), 'DES-%d %s' % (ksz*8, tag)))
        # 2) XOR 8 字节
        scores = []
        for t in top:
            raw = b64_8(t)
            o = bytes(x ^ key[i % len(key)] for i, x in enumerate(raw))
            scores.append(sane(o))
        best.append((sum(scores)/len(scores), 'XOR %s' % tag))
        # 3) XOR 后按 BE 解释
    best.sort(key=lambda x: -x[0])
    for sc, desc in best[:6]:
        buf.write('   平均分 %6.1f  %s\n' % (sc, desc))
    # 直接看 top1 若密钥正确的假设值
    raw = b64_8(top[0])
    buf.write('   top1 原始字节 %s\n' % raw.hex(' '))

txt = buf.getvalue()
open(os.path.join(OUT, 'norm_codec_probe2.txt'), 'w', encoding='utf-8').write(txt)
print(txt)
