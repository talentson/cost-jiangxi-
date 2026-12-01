# -*- coding: utf-8 -*-
"""经 ctypes 直接调用 GLDCrypt.dll 导出函数，对 token 锚点做真值对照（只读加载，不改文件）。

步骤：
1) 手工解析 PE 导出表，列出全部导出符号；
2) 读 c_DefDESKey 原始字节；
3) 以首锚点各候选明文块调用 DES / DESEncrypt / tripleDES / tripleDESEncrypt，
   与 token 原始 8 字节比对；并反向解密 token 看是否得到编号/名称。
输出 _recon/token_dll.txt
"""
from __future__ import annotations

import base64
import ctypes
import io
import os
import struct
import sys

sys.stdout.reconfigure(encoding="utf-8")

BIN = r"D:\Program Files\Glodon\GCCP\6.0-X64\Bin"
DLL = os.path.join(BIN, "GLDCrypt.dll")
OUT = r"D:\dsh\计价软件\_recon"
TSV = os.path.join(OUT, "token_index_anchors.tsv")


def parse_exports(data: bytes) -> list[tuple[str, int]]:
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    assert data[pe:pe + 4] == b"PE\0\0"
    opt = pe + 24
    magic = struct.unpack_from("<H", data, opt)[0]
    # PE32+ optional header: export dir at opt+112
    exp_rva, exp_size = struct.unpack_from("<II", data, opt + (112 if magic == 0x20B else 96))
    if exp_rva == 0:
        return []
    # 简化：按 section 把 RVA 映射到文件偏移
    nsec = struct.unpack_from("<H", data, pe + 6)[0]
    sec = opt + struct.unpack_from("<H", data, pe + 20)[0]
    sections = []
    for i in range(nsec):
        off = sec + i * 40
        va, vs, raw = struct.unpack_from("<III", data, off + 12)
        sections.append((va, vs, raw))

    def rva2off(rva):
        for va, vs, raw in sections:
            if va <= rva < va + max(vs, 1):
                return raw + (rva - va)
        return None

    eo = rva2off(exp_rva)
    nnames = struct.unpack_from("<I", data, eo + 24)[0]
    names_rva = struct.unpack_from("<I", data, eo + 32)[0]
    no = rva2off(names_rva)
    out = []
    for i in range(nnames):
        nrva = struct.unpack_from("<I", data, no + i * 4)[0]
        fo = rva2off(nrva)
        end = data.index(b"\0", fo)
        out.append((data[fo:end].decode("latin-1"), nrva))
    return out


def main() -> int:
    buf = io.StringIO()

    def p(*a):
        s = " ".join(str(x) for x in a)
        buf.write(s + "\n"); print(s)

    raw_dll = open(DLL, "rb").read()
    exports = parse_exports(raw_dll)
    p("导出符号 %d 个：" % len(exports))
    for name, rva in exports:
        if any(k in name for k in ("DES", "Aes", "RSA", "c_Def", "Encrypt", "Decrypt")):
            p("  0x%06x %s" % (rva, name))

    if hasattr(os, "add_dll_directory"):
        os.add_dll_directory(BIN)
    h = ctypes.WinDLL(DLL)
    p("\nDLL 句柄:", hex(h._handle))

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.GetProcAddress.restype = ctypes.c_void_p
    k32.GetProcAddress.argtypes = [ctypes.c_void_p, ctypes.c_char_p]

    def addr(name: str):
        return k32.GetProcAddress(ctypes.c_void_p(h._handle), name.encode("latin-1"))

    # 默认密钥（读取失败则沿用 11-07 已取证字节）
    KNOWN_KEY = bytes.fromhex("ce d2 ca c7 c1 f5 cf fe")
    key_addr = addr("?c_DefDESKey@@3QBEB")
    key = KNOWN_KEY
    if key_addr:
        try:
            ptr = ctypes.c_void_p.from_address(key_addr).value
            live = ctypes.string_at(ptr, 32)
            p("\nc_DefDESKey 运行时指针=%s 前32字节=%s" % (hex(ptr), live.hex(" ")))
            key = live
        except OSError as e:
            p("\nc_DefDESKey 运行时读取失败(%s)，沿用取证字节 %s" % (e, KNOWN_KEY.hex(" ")))
    else:
        p("\nc_DefDESKey 未找到，沿用取证字节 %s" % KNOWN_KEY.hex(" "))

    # 读锚点首条
    rows = []
    with open(TSV, encoding="utf-8") as f:
        next(f)
        for line in f:
            code, name, flag, tok, raw = line.rstrip("\n").split("\t")
            rows.append({"code": code, "name": name, "raw": bytes.fromhex(raw), "tok": tok})
    r0 = rows[0]
    p("\n首锚点 code=%s name=%s tok=%s raw=%s" % (
        r0["code"], r0["name"], r0["tok"], r0["raw"].hex(" ")))

    blocks = {
        "code_rpad0": r0["code"].encode().ljust(8, b"\0")[:8],
        "code_rpadsp": r0["code"].encode().ljust(8, b" ")[:8],
        "name_gbk8": r0["name"].encode("gbk")[:8].ljust(8, b"\0"),
        "codenum_i64": struct.pack("<q", int(r0["code"])),
    }

    UCHARP = ctypes.POINTER(ctypes.c_ubyte)
    funcs = {
        "DES": "?DES@@YAPEAEPEBEHQEAE_N@Z",
        "DESEncrypt": "?DESEncrypt@@YAPEAEPEBEHQEAE_N@Z",
        "tripleDES": "?tripleDES@@YAPEAEPEAEHQEBE_N@Z",
        "tripleDESEncrypt": "?tripleDESEncrypt@@YAPEAEPEBEHQEAE_N@Z",
    }
    resolved = {}
    for fn, sym in funcs.items():
        a = addr(sym)
        resolved[fn] = a
        p("  %-18s %s" % (fn, hex(a) if a else "NOT FOUND"))

    def call(fn, block: bytes, keybytes: bytes, encrypt: bool):
        a = resolved[fn]
        if not a:
            return None
        f = ctypes.WINFUNCTYPE(UCHARP, UCHARP, ctypes.c_int, UCHARP, ctypes.c_bool)(a)
        bp = (ctypes.c_ubyte * len(block)).from_buffer_copy(block)
        kp = (ctypes.c_ubyte * len(keybytes)).from_buffer_copy(keybytes)
        try:
            rp = f(bp, len(block), kp, encrypt)
            if not rp:
                return None
            return ctypes.string_at(rp, 16)
        except Exception as e:
            return ("ERR:%s" % e).encode()

    if key:
        for bn, blk in blocks.items():
            p("\n 明文块 %-12s = %s" % (bn, blk.hex(" ")))
            for fn in funcs:
                for enc in (True, False):
                    o = call(fn, blk, key[:8], enc)
                    if o is None:
                        continue
                    tag = "ENC" if enc else "DEC"
                    match = "  <<<MATCH" if o[:8] == r0["raw"] else ""
                    p("    %-18s %s -> %s%s" % (fn, tag, o[:8].hex(" "), match))

    # 反向：用默认 key DES/3DES 解密 token raw，看是否可打印
    p("\n== 解密 token raw 方向 ==")
    if key:
        for fn in funcs:
            o = call(fn, r0["raw"], key[:8], False)
            if o:
                p("  %-18s DEC token -> %s  (ascii=%r)" % (
                    fn, o[:8].hex(" "), o[:8].decode("latin-1")))

    os.makedirs(OUT, exist_ok=True)
    out = os.path.join(OUT, "token_dll.txt")
    open(out, "w", encoding="utf-8").write(buf.getvalue())
    p("\nwritten:", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
