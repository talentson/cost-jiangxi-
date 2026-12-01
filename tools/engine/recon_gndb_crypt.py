# -*- coding: utf-8 -*-
"""定位 GNDBEngine64.dll 对 GLDCrypt 加密入口的调用点与密钥指针（只读）。

已确认导入：tripleDESEncryptStream / DES / DESEncrypt / SHA1HashStream / getMD5。
其中 tripleDESEncryptStream 的签名是 (QIODevice* in, QIODevice* out,
uchar const* key, bool) —— 第 3 参数即密钥指针。本脚本打印调用前的
寄存器装载，据此直接读出密钥地址。
输出 _recon/gndb_crypt.txt
"""
from __future__ import annotations

import io
import os
import struct
import sys

sys.stdout.reconfigure(encoding="utf-8")

from capstone import Cs, CS_ARCH_X86, CS_MODE_64
from capstone.x86 import (X86_OP_MEM, X86_OP_IMM, X86_REG_RIP, X86_INS_CALL,
                          X86_INS_JMP)

PATH = r"D:\Program Files\Glodon\GCCP\6.0-X64\Construction\16\Core\GNDBEngine64.dll"
OUT = r"D:\dsh\计价软件\_recon"

b = open(PATH, "rb").read()
pe_off = struct.unpack_from("<I", b, 0x3C)[0]
nsec = struct.unpack_from("<H", b, pe_off + 6)[0]
optsz = struct.unpack_from("<H", b, pe_off + 20)[0]
opt = pe_off + 24
magic = struct.unpack_from("<H", b, opt)[0]
IMAGEBASE = struct.unpack_from("<Q", b, opt + 24)[0] if magic == 0x20B \
    else struct.unpack_from("<I", b, opt + 28)[0]
ddoff = opt + (112 if magic == 0x20B else 96)
imp_rva = struct.unpack_from("<I", b, ddoff + 8)[0]

SECS = []
so = opt + optsz
for i in range(nsec):
    s = so + i * 40
    nm = b[s:s + 8].rstrip(b"\0").decode("latin-1")
    vsize, vaddr, rawsz, rawptr = struct.unpack_from("<IIII", b, s + 8)
    chars = struct.unpack_from("<I", b, s + 36)[0]
    SECS.append(dict(name=nm, va=vaddr, vs=vsize, rp=rawptr, rs=rawsz, ch=chars))


def r2o(rva):
    for s in SECS:
        if s["va"] <= rva < s["va"] + max(s["vs"], s["rs"]):
            o = s["rp"] + (rva - s["va"])
            return o if 0 <= o < len(b) else None
    return None


def main() -> int:
    buf = io.StringIO()

    def p(*a):
        s = " ".join(str(x) for x in a)
        buf.write(s + "\n")
        print(s)

    slots = {}
    o = r2o(imp_rva)
    while o and o + 20 <= len(b):
        ilt, _ts, _fc, nrva, iat = struct.unpack_from("<IIIII", b, o)
        if not nrva:
            break
        no = r2o(nrva)
        dll = b[no:b.find(b"\0", no)].decode("latin-1", "replace") if no else "?"
        if dll == "GLDCrypt.dll":
            t = r2o(ilt or iat)
            slot = iat
            k = 0
            while t and t + 8 <= len(b):
                v = struct.unpack_from("<Q", b, t)[0]
                if v == 0:
                    break
                if v >> 63:
                    nm = "#ord%d" % (v & 0xFFFF)
                else:
                    fo = r2o(v & 0x7FFFFFFF)
                    nm = ""
                    if fo is not None:
                        e = b.find(b"\0", fo + 2)
                        nm = b[fo + 2:e].decode("latin-1", "replace")
                slots[IMAGEBASE + slot] = nm or "#unknown"
                p("槽 0x%X  %s" % (IMAGEBASE + slot, nm or "#unknown"))
                t += 8
                slot += 8
                k += 1
        o += 20

    FOCUS = {va: nm for va, nm in slots.items()
             if ("tripleDES" in nm or "DESEncrypt" in nm or "?DES@" in nm
                 or "SHA1Hash" in nm or "getMD5" in nm)}
    p("\n关注槽 %d 个: %s" % (len(FOCUS), ", ".join("0x%X=%s" % (v, n) for v, n in FOCUS.items())))
    if not FOCUS:
        open(os.path.join(OUT, "gndb_crypt.txt"), "w", encoding="utf-8").write(buf.getvalue())
        return 1

    md = Cs(CS_ARCH_X86, CS_MODE_64)
    md.detail = True
    md.skipdata = True
    code = [s for s in SECS if s["ch"] & 0x20000000]
    calls = []
    for s in code:
        data = b[s["rp"]: s["rp"] + s["rs"]]
        base = IMAGEBASE + s["va"]
        prev = []
        for ins in md.disasm(data, base):
            if ins.id == 0:
                continue
            if ins.id in (X86_INS_CALL, X86_INS_JMP):
                tgt = None
                try:
                    for op in ins.operands:
                        if op.type == X86_OP_MEM and op.mem.base == X86_REG_RIP:
                            tgt = ins.address + ins.size + op.mem.disp
                            break
                        if op.type == X86_OP_IMM:
                            tgt = op.imm
                            break
                except Exception:
                    tgt = None
                if tgt in FOCUS:
                    calls.append((ins, FOCUS[tgt], list(prev[-16:])))
            prev.append(ins)

    p("\n== 加密入口调用点 %d 处 ==" % len(calls))
    for i, (ins, who, ctx) in enumerate(calls[:20], 1):
        p("\n[%d] 0x%X  -> %s" % (i, ins.address, who))
        for x in ctx:
            p("     %016X  %-22s %s" % (x.address, x.bytes.hex(" "),
                                         x.mnemonic + " " + x.op_str))
        p("     %016X  %-22s %s   <<< CALL"
          % (ins.address, ins.bytes.hex(" "), ins.mnemonic + " " + ins.op_str))

    os.makedirs(OUT, exist_ok=True)
    open(os.path.join(OUT, "gndb_crypt.txt"), "w", encoding="utf-8").write(buf.getvalue())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
