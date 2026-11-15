# -*- coding: utf-8 -*-
"""B 轨第 6 步：补流式模式（CFB/OFB/CTR）与「体首为 IV」假设的试验。
背景：同 ident 的三个费率文件体 LCP=0 → 同 ident ≠ 同密钥流；
且 8/16 字节块重复为 0 → 非 ECB。故重点试 CFB/OFB/CTR + 跳过前 8/16 字节。
"""
import os, io, hashlib, zlib
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
import warnings; warnings.filterwarnings('ignore')

ROOT = r"D:\Program Files\Glodon\数据库30.0\江西"
OUT = r"D:\dsh\计价软件\out"
TARGETS = [r"定额库\江西2017序列定额\费率文件_增值税.GSP",
           r"定额库\江西2017序列定额\税改文件.GSP",
           r"清单库\工程量清单项目计量规范(2013-江西)\数据\清单基本信息.GSP"]

def score(o):
    if not o: return 0
    h = o[:16]
    if h[:2] in (b'\x78\x9c', b'\x78\x01', b'\x78\xda'): return 100
    if h[:2] == b'PK': return 95
    if h[:5] == b'<?xml' or h[:9] == b'<GSPModel': return 90
    return int(sum(1 for c in o[:256] if 32 <= c < 127 or c in (9,10,13))/256*60)

def dec_stream(key, data, mode, iv=None):
    try:
        iv = iv if iv is not None else b'\0' * 16
        c = Cipher(algorithms.AES(key), mode(iv))
        d = c.decryptor()
        return d.update(data) + d.finalize()
    except Exception:
        return None

buf = io.StringIO()
for rel in TARGETS:
    b = open(os.path.join(ROOT, rel), 'rb').read()
    ident, body = b[4:20], b[20:]
    buf.write('\n## %s ident=%s body=%d\n' % (os.path.basename(rel), ident.hex(), len(body)))
    keys = {
        'ident': ident,
        'md5(ident)': hashlib.md5(ident).digest(),
        'sha256(ident)': hashlib.sha256(ident).digest(),
        'ident*2': (ident + ident)[:32],
    }
    res = []
    for tag, key in keys.items():
        for off in (0, 8, 16):
            seg = body[off:]
            for mname, mk in (('CFB', lambda iv: modes.CFB(iv)),
                              ('OFB', lambda iv: modes.OFB(iv)),
                              ('CTR', lambda iv: modes.CTR(iv))):
                for ivtag, iv in (('iv0', b'\0'*16), ('iv=ident', ident),
                                  ('iv=body前16', body[:16])):
                    o = dec_stream(key, seg, mk, iv)
                    if o:
                        res.append((score(o), '%s key=%s off=%d %s' % (mname, tag, off, ivtag), o))
    res.sort(key=lambda t: -t[0])
    for sc, desc, o in res[:5]:
        buf.write('  score=%3d  %-44s head=%s\n' % (sc, desc, o[:16].hex(' ')))

txt = buf.getvalue()
open(os.path.join(OUT, 'gsp_crypto_try3.txt'), 'w', encoding='utf-8').write(txt)
print(txt)
