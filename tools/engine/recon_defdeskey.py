# -*- coding: utf-8 -*-
"""探测 c_DefDESKey 指针的初始化时机（只读）。

`?c_DefDESKey@@3QBEB` 是 `unsigned char const * const` —— 一个指针变量，
加载时为 -1，需运行时初始化。本脚本：
  1) 加载 GLDCrypt.dll，读指针初值；
  2) 加载 GWPBase64.dll，调 initGlobalKeyValues / initGlobalQ4KeyValues；
  3) 再读指针，若有效则 dump 密钥字节并直接试解 token；
  4) 同时检查 initGlobalKeyValues 写出的 16 字节是否稳定（再调一次对比）。
输出 _recon/defdeskey.txt
"""
from __future__ import annotations

import base64
import ctypes
import io
import os
import struct
import sys

sys.stdout.reconfigure(encoding="utf-8")

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

BIN = r"D:\Program Files\Glodon\GCCP\6.0-X64\Bin"
OUT = r"D:\dsh\计价软件\_recon"
IDX = (r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2017序列定额\定额库"
       r"\江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)\数据\人材机索引.Index")
SYM_KEY = b"?c_DefDESKey@@3QBEB"
SYM_INIT = b"?initGlobalKeyValues@GBQEncryptUtils@@SAXXZ"
SYM_INITQ4 = b"?initGlobalQ4KeyValues@GBQEncryptUtils@@SAXXZ"
GWP_AES_OFF = 0x00C970


def data_rva(path: str):
    b = open(path, "rb").read()
    pe = struct.unpack_from("<I", b, 0x3C)[0]
    nsec = struct.unpack_from("<H", b, pe + 6)[0]
    optsz = struct.unpack_from("<H", b, pe + 20)[0]
    so = pe + 24 + optsz
    for i in range(nsec):
        s = so + i * 40
        nm = b[s:s + 8].rstrip(b"\0").decode("latin-1")
        vsize, vaddr, rawsz, rawptr = struct.unpack_from("<IIII", b, s + 8)
        if nm == ".data":
            return vaddr
    return None


def parse_index():
    d = open(IDX, "rb").read()
    rows, i, n = [], 0, len(d)
    while i + 2 < n:
        if i + 6 > n:
            break
        rid = struct.unpack_from("<i", d, i)[0]; i += 4
        lc = d[i]; i += 1
        code = d[i:i + lc]; i += lc
        ln = d[i]; i += 1
        i += ln
        i += 4
        lt = d[i]; i += 1
        tok = d[i:i + lt]; i += lt
        try:
            raw = base64.b64decode(tok)
        except Exception:
            break
        if len(raw) == 8:
            rows.append((rid & 0xFFFFFFFF, code.decode("ascii", "replace"), raw))
    return rows


def main() -> int:
    buf = io.StringIO()

    def p(*a):
        s = " ".join(str(x) for x in a)
        buf.write(s + "\n")
        print(s)

    if hasattr(os, "add_dll_directory"):
        os.add_dll_directory(BIN)
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.GetProcAddress.restype = ctypes.c_void_p
    k32.GetProcAddress.argtypes = [ctypes.c_void_p, ctypes.c_char_p]

    gld = ctypes.WinDLL(os.path.join(BIN, "GLDCrypt.dll"))
    gwp = ctypes.WinDLL(os.path.join(BIN, "GWPBase64.dll"))

    slot = k32.GetProcAddress(ctypes.c_void_p(gld._handle), SYM_KEY)
    p("c_DefDESKey 符号地址 = %s" % (hex(slot) if slot else "NOT FOUND"))
    if not slot:
        open(os.path.join(OUT, "defdeskey.txt"), "w", encoding="utf-8").write(buf.getvalue())
        return 1

    def read_ptr():
        try:
            return ctypes.c_void_p.from_address(slot).value
        except Exception as e:
            p("  读指针异常 %s" % e)
            return None

    def dump_key(tag):
        pv = read_ptr()
        p("  [%s] 指针 = %s" % (tag, hex(pv) if pv else "None"))
        if pv and pv != 0 and pv < 0x7FFFFFFFFFFF:
            try:
                kb = ctypes.string_at(pv, 32)
                p("    指向字节(32) = %s" % kb.hex(" "))
                return kb
            except Exception as e:
                p("    读指向内存失败 %s" % e)
        return None

    p("\n== 1. 加载后未初始化 ==")
    dump_key("before")

    p("\n== 2. 调用 initGlobalKeyValues ==")
    a = k32.GetProcAddress(ctypes.c_void_p(gwp._handle), SYM_INIT)
    try:
        ctypes.WINFUNCTYPE(None)(a)()
        p("  调用完成")
    except Exception as e:
        p("  异常 %s" % e)
    dump_key("after init")

    p("\n== 3. 调用 initGlobalQ4KeyValues ==")
    a2 = k32.GetProcAddress(ctypes.c_void_p(gwp._handle), SYM_INITQ4)
    try:
        ctypes.WINFUNCTYPE(None)(a2)()
        p("  调用完成")
    except Exception as e:
        p("  异常 %s" % e)
    dump_key("after initQ4")

    p("\n== 4. GWP 的 16 字节全局是否稳定（再调一次）==")
    drva = data_rva(os.path.join(BIN, "GWPBase64.dll"))
    k1 = ctypes.string_at(gwp._handle + drva + GWP_AES_OFF, 16)
    try:
        ctypes.WINFUNCTYPE(None)(a)()
    except Exception:
        pass
    k2 = ctypes.string_at(gwp._handle + drva + GWP_AES_OFF, 16)
    p("  第一次 %s" % k1.hex(" "))
    p("  第二次 %s" % k2.hex(" "))
    p("  %s" % ("相同（固定常量）" if k1 == k2 else "不同（随机生成，不能作为跨会话密钥）"))

    os.makedirs(OUT, exist_ok=True)
    open(os.path.join(OUT, "defdeskey.txt"), "w", encoding="utf-8").write(buf.getvalue())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
