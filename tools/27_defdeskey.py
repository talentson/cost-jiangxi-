# -*- coding: utf-8 -*-
"""B 轨第 4b 步：静态从 GLDCrypt.dll 取 c_DefDESKey 指向的字节（不加载 DLL）。
做法：解析导出表拿到 c_DefDESKey 的 RVA → 读其 8 字节指针（= ImageBase+RVA 的预置值）→
减 ImageBase 得密钥数据的 RVA → 映射到文件偏移读出。
再用该密钥对 GSP body 试 DES（TripleDES 8 字节键 == 单 DES）。
"""
import os, struct, io, re
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
import warnings; warnings.filterwarnings('ignore')

BIN = r"D:\Program Files\Glodon\GCCP\7.0-X64\Bin"
OUT = r"D:\dsh\计价软件\out"
ROOT = r"D:\Program Files\Glodon\数据库30.0\江西"

def u16(b,o): return struct.unpack_from('<H',b,o)[0]
def u32(b,o): return struct.unpack_from('<I',b,o)[0]
def u64(b,o): return struct.unpack_from('<Q',b,o)[0]

class PE:
    def __init__(self, path):
        self.b = open(path,'rb').read()
        b = self.b
        e = u32(b,0x3C); coff = e+4
        nsec = u16(b,coff+2); optsz = u16(b,coff+16); opt = coff+20
        self.plus = u16(b,opt) == 0x20b
        self.imagebase = u64(b,opt+24) if self.plus else u32(b,opt+28)
        dd = opt + (112 if self.plus else 96)
        nrva = u32(b,dd-4)
        self.dirs = {i:(u32(b,dd+i*8),u32(b,dd+i*8+4)) for i in range(min(nrva,16))}
        self.secs = []
        so = opt + optsz
        for i in range(nsec):
            s = so+i*40
            name = b[s:s+8].rstrip(b'\0').decode('latin-1')
            vsize,vaddr,rawsz,rawptr = struct.unpack_from('<IIII',b,s+8)
            self.secs.append((name,vaddr,vsize,rawptr,rawsz))
    def r2o(self, rva):
        for name,vaddr,vsize,rawptr,rawsz in self.secs:
            if vaddr <= rva < vaddr + max(vsize,rawsz):
                return rawptr + (rva - vaddr)
        return None
    def exports(self):
        rva,size = self.dirs.get(0,(0,0))
        if not rva: return {}
        off = self.r2o(rva)
        nfun = u32(self.b,off+20); nnames = u32(self.b,off+24)
        funcs = u32(self.b,off+28); names = u32(self.b,off+32); ords = u32(self.b,off+36)
        out = {}
        no = self.r2o(names); oo = self.r2o(ords); fo = self.r2o(funcs)
        for i in range(nnames):
            nr = u32(self.b,no+i*4); p = self.r2o(nr)
            if p is None: continue
            nm = self.b[p:self.b.index(b'\0',p)].decode('latin-1')
            oi = u16(self.b,oo+i*2)
            out[nm] = u32(self.b,fo+oi*4)
        return out

buf = io.StringIO()
pe = PE(os.path.join(BIN,'GLDCrypt.dll'))
ex = pe.exports()
buf.write('GLDCrypt.dll ImageBase = 0x%X  导出 %d 个\n' % (pe.imagebase, len(ex)))
des_syms = {k:v for k,v in ex.items() if 'DES' in k or 'des' in k.lower()}
buf.write('含 DES 的导出: %s\n' % list(des_syms)[:20])

target = None
for k in ex:
    if 'c_DefDESKey' in k:
        target = k; break
buf.write('c_DefDESKey 导出符号: %r\n' % target)
keybytes = None
if target:
    rva = ex[target]
    off = pe.r2o(rva)
    buf.write('  符号 RVA=0x%X 文件偏移=0x%X\n' % (rva, off))
    ptr = u64(pe.b, off)
    buf.write('  变量值(预置指针)=0x%X\n' % ptr)
    if pe.imagebase <= ptr < pe.imagebase + 0x2000000:
        krva = ptr - pe.imagebase
        koff = pe.r2o(krva)
        buf.write('  指向 RVA=0x%X 文件偏移=%s\n' % (krva, koff))
        if koff is not None:
            keybytes = pe.b[koff:koff+32]
            buf.write('  前32字节: %s\n' % keybytes.hex(' '))

def score(o):
    if not o: return 0
    h = o[:16]
    if h[:2] in (b'\x78\x9c',b'\x78\x01',b'\x78\xda'): return 100
    if h[:2] == b'PK': return 95
    if h[:5] == b'<?xml' or h[:9] == b'<GSPModel': return 90
    return int(sum(1 for c in o[:256] if 32 <= c < 127 or c in (9,10,13))/256*60)

def dec(key, data, mode):
    try:
        c = Cipher(algorithms.TripleDES(key), mode); d = c.decryptor()
        n = len(data)-len(data)%8
        return d.update(data[:n])+d.finalize()
    except Exception:
        return None

if keybytes:
    cases = []
    for rel in (r"定额库\江西2017序列定额\费率文件_增值税.GSP",
                r"清单库\工程量清单项目计量规范(2013-江西)\数据\清单基本信息.GSP"):
        b = open(os.path.join(ROOT, rel),'rb').read()
        cases.append((os.path.basename(rel), b[4:20], b[20:]))
    buf.write('\n== 用 c_DefDESKey 试 DES ==\n')
    for name, ident, body in cases:
        buf.write('\n%s\n' % name)
        for ksz in (8,16,24):
            k = keybytes[:ksz]
            for mname, mode in (('ECB',modes.ECB()), ('CBC0',modes.CBC(b'\0'*8)),
                                ('CBCiv',modes.CBC(ident[:8]))):
                o = dec(k, body, mode)
                if o:
                    buf.write('  key%2d %-6s score=%3d head=%s\n' % (ksz*8,mname,score(o),o[:16].hex(' ')))

txt = buf.getvalue()
open(os.path.join(OUT,'gsp_des_keytry.txt'),'w',encoding='utf-8').write(txt)
print(txt)
