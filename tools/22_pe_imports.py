# -*- coding: utf-8 -*-
"""B 轨第 1 步：最小 PE 解析，列出 GSPEngine.dll / GSP.dll / GLDCrypt.dll / GLCZip.dll 的导入 DLL/函数，
并按关键词扫字符串（AES/RC4/DES/TEA/zlib/inflate/密码学 API）。只读复制 DLL 到 out/dll/。
"""
import os, struct, shutil, re, io

BIN = r"D:\Program Files\Glodon\GCCP\7.0-X64\Bin"
OUT = r"D:\dsh\计价软件\out"
DLLDIR = os.path.join(OUT, 'dll')
os.makedirs(DLLDIR, exist_ok=True)

TARGETS = ['GSPEngine.dll', 'GSP.dll', 'GLDCrypt.dll', 'GLCZip.dll', 'GLDZip.dll', 'GSCRSAEngine.dll']

def u16(b, o): return struct.unpack_from('<H', b, o)[0]
def u32(b, o): return struct.unpack_from('<I', b, o)[0]

def pe_info(b):
    if b[:2] != b'MZ':
        return None
    e_lfanew = u32(b, 0x3C)
    if b[e_lfanew:e_lfanew+4] != b'PE\0\0':
        return None
    coff = e_lfanew + 4
    machine = u16(b, coff)
    nsec = u16(b, coff + 2)
    optsz = u16(b, coff + 16)
    opt = coff + 20
    magic = u16(b, opt)
    pe32plus = magic == 0x20b
    imagebase = struct.unpack_from('<Q' if pe32plus else '<I', b, opt + 24)[0]
    dd = opt + (112 if pe32plus else 96)
    nrva = u32(b, dd - 4)
    dirs = {}
    for i in range(min(nrva, 16)):
        rva = u32(b, dd + i*8)
        sz = u32(b, dd + i*8 + 4)
        dirs[i] = (rva, sz)
    secs = []
    so = opt + optsz
    for i in range(nsec):
        s = so + i*40
        name = b[s:s+8].rstrip(b'\0').decode('latin-1')
        vsize, vaddr, rawsz, rawptr = struct.unpack_from('<IIII', b, s+8)
        secs.append((name, vaddr, vsize, rawptr, rawsz))
    def rva2off(rva):
        for name, vaddr, vsize, rawptr, rawsz in secs:
            if vaddr <= rva < vaddr + max(vsize, rawsz):
                return rawptr + (rva - vaddr)
        return None
    return dict(pe32plus=pe32plus, imagebase=imagebase, dirs=dirs, secs=secs, rva2off=rva2off)

def imports(b, pi):
    out = {}
    rva, size = pi['dirs'].get(1, (0, 0))
    if not rva:
        return out
    off = pi['rva2off'](rva)
    if off is None:
        return out
    while True:
        ilt = u32(b, off); name_rva = u32(b, off + 12); oft = u32(b, off + 16)
        if not (ilt or name_rva):
            break
        noff = pi['rva2off'](name_rva)
        dll = b[noff:b.index(b'\0', noff)].decode('latin-1') if noff else '?'
        names = []
        thunk = ilt or oft
        toff = pi['rva2off'](thunk) if thunk else None
        if toff:
            k = 0
            while True:
                val = struct.unpack_from('<Q' if pi['pe32plus'] else '<I', b, toff + k*(8 if pi['pe32plus'] else 4))[0]
                if val == 0:
                    break
                if not (val & (1 << (63 if pi['pe32plus'] else 31))):
                    hnoff = pi['rva2off'](val & 0x7fffffff)
                    if hnoff:
                        nm = b[hnoff+2:b.index(b'\0', hnoff+2)].decode('latin-1')
                        names.append(nm)
                k += 1
        out[dll] = names
        off += 20
    return out

CRYPTO_KW = [b'CryptEncrypt', b'CryptDecrypt', b'CryptAcquireContext', b'BCryptEncrypt', b'EVP_',
             b'AES', b'RC4', b'ARCFOUR', b'DES', b'3DES', b'TEA', b'XTEA', b'Blowfish', b'ChaCha',
             b'inflate', b'deflate', b'zlib', b'uncompress', b'ZLIB', b'MD5', b'SHA1', b'SHA256',
             b'Rijndael', b'CryptoPP', b'glodon', b'Glodon', b'GLD']

buf = io.StringIO()
for t in TARGETS:
    p = os.path.join(BIN, t)
    if not os.path.exists(p):
        buf.write('MISSING %s\n' % t); continue
    shutil.copy2(p, os.path.join(DLLDIR, t))
    b = open(p, 'rb').read()
    buf.write('\n######## %s  %d bytes\n' % (t, len(b)))
    pi = pe_info(b)
    if not pi:
        buf.write('  非 PE\n'); continue
    buf.write('  PE32+ = %s  节: %s\n' % (pi['pe32plus'], [(s[0], s[2]) for s in pi['secs']]))
    imps = imports(b, pi)
    allf = sum(len(v) for v in imps.values())
    buf.write('  导入 DLL %d 个 / 函数 %d 个\n' % (len(imps), allf))
    prio = [d for d in imps if re.search(r'crypt|ssl|crypto|zip|zlib', d, re.I)]
    for d in prio:
        buf.write('   * %s (%d): %s\n' % (d, len(imps[d]), ', '.join(imps[d][:25])))
    # 关键词字符串扫描
    hits = {}
    for kw in CRYPTO_KW:
        idx = b.find(kw)
        if idx >= 0:
            hits[kw.decode()] = idx
    buf.write('  关键词命中: %s\n' % hits)
    # 找 Base64/表 常量、可疑 key 串
    for pat in (rb'[ -~]{16,}',):
        strs = [m.group() for m in re.finditer(pat, b)]
    cand = [s for s in strs if re.search(rb'(?i)(aes|rc4|des|tea|key|salt|iv|passw|secret)', s)]
    buf.write('  可疑常量串样例: %s\n' % [s[:60] for s in cand[:12]])
    # 固定短串 0123456789 / 12345678
    for c in (b'12345678', b'0123456789abcdef', b'1234567812345678'):
        if c in b:
            buf.write('  含固定串 %r @ %d\n' % (c, b.find(c)))

txt = buf.getvalue()
open(os.path.join(OUT, 'dll_scan.txt'), 'w', encoding='utf-8').write(txt)
print(txt)
