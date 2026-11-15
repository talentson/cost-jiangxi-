# -*- coding: utf-8 -*-
"""B 轨第 4 步：向 GLDCrypt.dll 取 c_DefDESKey 常量与实际 DES 行为（本机只读加载，不修改任何文件）。
再做：用该密钥对 GSP body 试 DES-ECB/CBC，评分看是否出现 zlib/XML。
"""
import ctypes, os, io, zlib, sys
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
import warnings
warnings.filterwarnings('ignore')

BIN = r"D:\Program Files\Glodon\GCCP\7.0-X64\Bin"
OUT = r"D:\dsh\计价软件\out"
ROOT = r"D:\Program Files\Glodon\数据库30.0\江西"

buf = io.StringIO()
if hasattr(os, 'add_dll_directory'):
    os.add_dll_directory(BIN)
try:
    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    h = ctypes.WinDLL(os.path.join(BIN, 'GLDCrypt.dll'))
except Exception as e:
    print('加载失败:', e); sys.exit(1)

buf.write('GLDCrypt.dll 已加载\n')

def proc_addr(name_bytes):
    try:
        hh = h._handle
    except AttributeError:
        hh = None
    k32.GetProcAddress.restype = ctypes.c_void_p
    k32.GetProcAddress.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    p = k32.GetProcAddress(ctypes.c_void_p(hh), name_bytes)
    return p

SYMS = [b'?c_DefDESKey@@3QBEB', b'?DES@@YAPEAEPEBEHQEAE_N@Z', b'?DESEncrypt@@YAPEAEPEBEHQEAE_N@Z']
addr = {}
for s in SYMS:
    a = proc_addr(s)
    addr[s.decode()] = a
    buf.write('  %-40s -> %s\n' % (s.decode(), hex(a) if a else 'NOT FOUND'))

# 读 c_DefDESKey（const unsigned char* const 变量）
key = None
a = addr.get('?c_DefDESKey@@3QBEB')
if a:
    ptr = ctypes.c_void_p.from_address(a).value
    buf.write('  c_DefDESKey 指针 = %s\n' % (hex(ptr) if ptr else None))
    if ptr:
        raw = ctypes.string_at(ptr, 32)
        buf.write('  前32字节: %s\n' % raw.hex(' '))
        key = raw
        # 试取可打印 ASCII
        asc = raw[:8].decode('latin-1')
        buf.write('  前8字节 ASCII: %r\n' % asc)

# 用该 key 试 DES
def dec(key, data, mode):
    try:
        c = Cipher(algorithms.TripleDES(key), mode)
        d = c.decryptor()
        n = len(data) - len(data) % 8
        return d.update(data[:n]) + d.finalize()
    except Exception:
        return None

def score(o):
    if not o: return 0
    hh = o[:16]
    if hh[:2] in (b'\x78\x9c', b'\x78\x01', b'\x78\xda'): return 100
    if hh[:2] == b'PK': return 95
    if hh[:5] == b'<?xml' or hh[:9] == b'<GSPModel': return 90
    return int(sum(1 for c in o[:256] if 32 <= c < 127 or c in (9,10,13))/256*60)

if key:
    cases = []
    for rel in (r"定额库\江西2017序列定额\费率文件_增值税.GSP",
                r"清单库\工程量清单项目计量规范(2013-江西)\数据\清单基本信息.GSP"):
        b = open(os.path.join(ROOT, rel), 'rb').read()
        cases.append((os.path.basename(rel), b[4:20], b[20:]))
    buf.write('\n== 用 c_DefDESKey 试 DES ==\n')
    for name, ident, body in cases:
        buf.write('\n%s\n' % name)
        for ksz in (8, 16, 24):
            k = key[:ksz]
            for mname, mode in (('ECB', modes.ECB()),
                                ('CBC0', modes.CBC(b'\0'*8)),
                                ('CBCiv8', modes.CBC(ident[:8]))):
                o = dec(k, body, mode)
                if o:
                    buf.write('  key%2d %-6s score=%3d head=%s\n' % (ksz*8, mname, score(o), o[:16].hex(' ')))

txt = buf.getvalue()
open(os.path.join(OUT, 'gsp_des_keytry.txt'), 'w', encoding='utf-8').write(txt)
print(txt)
