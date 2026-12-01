# -*- coding: utf-8 -*-
"""直接询问 DLL：把已知明文交给 GBQEncryptUtils 加密，看是否产出 token（只读）。

不再盲猜算法/密钥，改为调用产品自身的加密出口：
  GBQEncryptUtils::getTextToDesEncryptedText(const QString&) -> QString
  GWPEncryptUtil::encryptString(QString) -> QString
  GBQEncryptUtils::encryptParam(const QString&) -> QString
QString 经 Qt5Core 的 QString::fromUtf8 构造、toUtf8 取回。

判定：返回值等于锚点 token 的 base64 文本即破案。
输出 _recon/ask_dll.txt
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
OUT = r"D:\dsh\计价软件\_recon"
IDX = (r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2017序列定额\定额库"
       r"\江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)\数据\人材机索引.Index")

QTFROM = [b"?fromUtf8@QString@@SA?AV1@PEBDH@Z",
          b"?fromLatin1@QString@@SA?AV1@PEBDH@Z"]
QTTOUTF8 = [b"?toUtf8@QString@@QEBA?AVQByteArray@@XZ",
            b"?toLocal8Bit@QString@@QEBA?AVQByteArray@@XZ"]
QTCDATA = [b"?constData@QByteArray@@QEBAPEBDXZ", b"?data@QByteArray@@QEBAPEBDXZ"]
QTSIZE = [b"?size@QByteArray@@QEBAHXZ", b"?length@QByteArray@@QEBAHXZ"]

ENCRYPTERS = [
    ("getTextToDesEncryptedText", b"?getTextToDesEncryptedText@GBQEncryptUtils@@SA?AVQString@@AEBV2@@Z"),
    ("encryptParam", b"?encryptParam@GBQEncryptUtils@@SA?AVQString@@AEBV2@@Z"),
    ("encryptString", b"?encryptString@GWPEncryptUtil@@SA?AVQString@@V2@@Z"),
    ("getEncrptString", b"?getEncrptString@GWPEncryptUtil@@SA?AVstd@@AEBVQString@@@Z"),
]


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
        name = d[i:i + ln]; i += ln
        i += 4
        lt = d[i]; i += 1
        tok = d[i:i + lt]; i += lt
        try:
            rows.append((rid & 0xFFFFFFFF, code.decode("ascii"), name.decode("gbk"),
                         tok.decode("ascii")))
        except Exception:
            break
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

    qt = ctypes.WinDLL(os.path.join(BIN, "Qt5Core.dll"))
    gwp = ctypes.WinDLL(os.path.join(BIN, "GWPBase64.dll"))

    def first(h, names):
        for nm in names:
            a = k32.GetProcAddress(ctypes.c_void_p(h._handle), nm)
            if a:
                return nm.decode(), a
        return None, None

    fn_from, a_from = first(qt, QTFROM)
    fn_to, a_to = first(qt, QTTOUTF8)
    fn_cd, a_cd = first(qt, QTCDATA)
    fn_sz, a_sz = first(qt, QTSIZE)
    p("Qt: %s=%s  %s=%s  %s=%s  %s=%s" % (fn_from, bool(a_from), fn_to, bool(a_to),
                                          fn_cd, bool(a_cd), fn_sz, bool(a_sz)))
    if not (a_from and a_to and a_cd):
        p("Qt QString 入口不全，无法构造 QString，终止")
        os.makedirs(OUT, exist_ok=True)
        open(os.path.join(OUT, "ask_dll.txt"), "w", encoding="utf-8").write(buf.getvalue())
        return 1

    # QString QString::fromUtf8(const char*, int)  -- 返回 QString(8 字节)
    F_FROM = ctypes.WINFUNCTYPE(ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int)(a_from)
    # QByteArray QString::toUtf8() const
    F_TO = ctypes.WINFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p)(a_to)
    # const char* QByteArray::constData() const
    F_CD = ctypes.WINFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p)(a_cd)
    F_SZ = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p)(a_sz) if a_sz else None

    def mkstr(s: str):
        return F_FROM(s.encode("utf-8"), -1)

    def rdstr(q: int) -> str:
        if not q:
            return ""
        ba = F_TO(q)
        if not ba:
            return ""
        ptr = F_CD(ba)
        n = F_SZ(ba) if F_SZ else 64
        if not ptr:
            return ""
        return ctypes.string_at(ptr, max(0, min(n, 4096))).decode("utf-8", "replace")

    # 初始化全局密钥
    a_init = k32.GetProcAddress(ctypes.c_void_p(gwp._handle),
                                b"?initGlobalKeyValues@GBQEncryptUtils@@SAXXZ")
    if a_init:
        try:
            ctypes.WINFUNCTYPE(None)(a_init)()
            p("initGlobalKeyValues 调用完成")
        except Exception as e:
            p("initGlobalKeyValues 异常: %s" % e)

    rows = parse_index()
    r0 = rows[0]
    p("\n首锚点 id=%d code=%s name=%s tok=%s" % (r0[0], r0[1], r0[2], r0[3]))
    p("     token 原始字节 = %s" % base64.b64decode(r0[3]).hex(" "))

    trials = {
        "code": r0[1],
        "name": r0[2],
        "code+name": r0[1] + r0[2],
        "id_dec": str(r0[0]),
        "code_dash": "-".join([r0[1][:2], r0[1][2:4], r0[1][4:6], r0[1][6:]]),
    }

    for label, sym in ENCRYPTERS:
        a = k32.GetProcAddress(ctypes.c_void_p(gwp._handle), sym)
        p("\n== %s @ %s ==" % (label, hex(a) if a else "NOT FOUND"))
        if not a:
            continue
        by_value = sym.endswith(b"V2@@Z") and b"AEBV2@" not in sym
        F = ctypes.WINFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p)(a)
        for tn, txt in trials.items():
            try:
                q = mkstr(txt)
                if not q:
                    p("   %-11s 构造 QString 失败" % tn)
                    continue
                if by_value:
                    rq = F(q)
                else:
                    # QString const& : 传「存放 QString(8B d 指针) 的内存地址」
                    holder = ctypes.c_void_p(q)
                    rq = F(ctypes.byref(holder))
                out = rdstr(rq)
                mark = ""
                if out.strip() == r0[3]:
                    mark = "   <<<<<< MATCH token"
                elif out:
                    try:
                        if base64.b64decode(out + "=" * (-len(out) % 4)) == base64.b64decode(r0[3]):
                            mark = "   <<<<<< MATCH raw"
                    except Exception:
                        pass
                p("   %-11s %-24r -> %r%s" % (tn, txt[:24], out[:40], mark))
            except Exception as e:
                p("   %-11s 异常 %s" % (tn, e))

    os.makedirs(OUT, exist_ok=True)
    open(os.path.join(OUT, "ask_dll.txt"), "w", encoding="utf-8").write(buf.getvalue())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
