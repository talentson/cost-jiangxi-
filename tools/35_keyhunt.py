# -*- coding: utf-8 -*-
"""P0-1 第 3 步：在 DLL 常量区里暴力搜 8 字节 DES 键。
判据：满足「DES 解密本册最高频记号 = FF×8(-1) 或 00×8(0)」的键，误报概率 ~2^-64，命中即可信。
同时搜 16/24 字节 3DES 键、16 字节 TEA 键（按 4/8 字节对齐滑窗）。
"""
import os, io, re, struct, base64, sys, time
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
import warnings; warnings.filterwarnings('ignore')

DLL = r"D:\dsh\计价软件\out\dll"
OUT = r"D:\dsh\计价软件\out"

TOK1 = b'mHEIK7SBGYc='      # 本册最高频记号（2017/2004 两册相同）
TOK2 = b'zDWNtjD+7bc='      # 另一高频占位记号
TOK3 = b'WfrC8d5p00I='      # 第二高频

def u16(b,o): return struct.unpack_from('<H',b,o)[0]
def u32(b,o): return struct.unpack_from('<I',b,o)[0]

def sections(path):
    b = open(path,'rb').read()
    e = u32(b,0x3C); coff = e+4
    nsec = u16(b,coff+2); optsz = u16(b,coff+16); opt = coff+20
    so = opt + optsz
    out = []
    for i in range(nsec):
        s = so + i*40
        name = b[s:s+8].rstrip(b'\0').decode('latin-1')
        vsize,vaddr,rawsz,rawptr = struct.unpack_from('<IIII', b, s+8)
        out.append((name, rawptr, min(rawsz, len(b)-rawptr)))
    return b, out

def des_dec8(key8, blk):
    c = Cipher(algorithms.TripleDES(key8), modes.ECB())
    d = c.decryptor()
    return d.update(blk) + d.finalize()

def des_dec24(key24, blk):
    c = Cipher(algorithms.TripleDES(key24), modes.ECB())
    d = c.decryptor()
    return d.update(blk) + d.finalize()

tok1 = base64.b64decode(TOK1)
tok2 = base64.b64decode(TOK2)
tok3 = base64.b64decode(TOK3)
TARGETS = (b'\xff'*8, b'\x00'*8)

buf = io.StringIO()
buf.write('目标：DES 解密 %r -> FF×8 或 00×8\n\n' % TOK1.decode())
found = []
t0 = time.time()
for dll in ('GLDCrypt.dll', 'GSPEngine.dll', 'GSP.dll', 'GLDZip.dll', 'GLDCommon.dll'):
    p = os.path.join(DLL, dll)
    if not os.path.exists(p):
        buf.write('MISSING %s\n' % dll); continue
    b, secs = sections(p)
    total = 0
    for name, off, size in secs:
        if name.lower() not in ('.rdata', '.data', '.text'):
            continue
        seg = b[off:off+size]
        # 8 字节滑窗（4 字节步长）
        for i in range(0, len(seg) - 8, 4):
            key = seg[i:i+8]
            if key in (b'\x00'*8, b'\xff'*8):
                continue
            try:
                o = des_dec8(key, tok1)
            except Exception:
                continue
            total += 1
            if o in TARGETS:
                found.append((dll, name, i + off, key.hex(), o.hex(), 'DES8'))
            # 用第二记号二次确认
        if total > 400000:
            break
    buf.write('%-16s 试 8 字节键 %6d 次\n' % (dll, total))
    if found:
        break

buf.write('\n命中 %d 个：\n' % len(found))
for f in found[:10]:
    buf.write('  %s %s @0x%X key=%s -> %s (%s)\n' % f)

# 若有候选，用其它记号与 int64/double 再验
if found:
    key = bytes.fromhex(found[0][3])
    buf.write('\n用候选键 %s 解几个记号：\n' % key.hex())
    for t in (TOK1, TOK2, TOK3, b'PcBdtLxrVBg=', b'aINn3AcVNBA='):
        raw = base64.b64decode(t)
        o = des_dec8(key, raw)
        buf.write('  %-14s -> %s  int64=%d  double=%g\n' % (t.decode(), o.hex(' '),
                  struct.unpack('<q', o)[0], struct.unpack('<d', o)[0]))

buf.write('\n耗时 %.1f s\n' % (time.time()-t0))
txt = buf.getvalue()
open(os.path.join(OUT, 'norm_keyhunt.txt'), 'w', encoding='utf-8').write(txt)
print(txt)
