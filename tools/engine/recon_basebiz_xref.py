# -*- coding: utf-8 -*-
"""在 BaseBizModule64.dll 中定位 c_DefDESKey 常量的引用点（只读）。

1) 解析节表，把文件偏移 0x1BB24C0 换算为 VA；
2) dump 该处上下文，判断常量长度与相邻数据；
3) 线性反汇编所有可执行节，收集指向该 VA 的 RIP-relative 引用；
4) 打印每个引用点前后指令，为后续还原 token 编解码做准备。
输出 _recon/basebiz_xref.txt
"""
from __future__ import annotations

import io
import os
import struct
import sys

sys.stdout.reconfigure(encoding="utf-8")

try:
    from capstone import Cs, CS_ARCH_X86, CS_MODE_64
    from capstone.x86 import X86_OP_MEM, X86_REG_RIP
except Exception as e:  # pragma: no cover
    print("capstone 不可用: %s" % e)
    raise SystemExit(2)

PATH = r"D:\Program Files\Glodon\GCCP\6.0-X64\Construction\16\Core\BaseBizModule64.dll"
OUT = r"D:\dsh\计价软件\_recon"
KEY_OFF = 0x1BB24C0


class PE:
    def __init__(self, b: bytes):
        self.b = b
        pe = struct.unpack_from("<I", b, 0x3C)[0]
        self.pe = pe
        self.nsec = struct.unpack_from("<H", b, pe + 6)[0]
        optsz = struct.unpack_from("<H", b, pe + 20)[0]
        opt = pe + 24
        magic = struct.unpack_from("<H", b, opt)[0]
        self.magic = magic
        self.imagebase = struct.unpack_from("<Q", b, opt + 24)[0] if magic == 0x20B \
            else struct.unpack_from("<I", b, opt + 28)[0]
        self.secs = []
        so = opt + optsz
        for i in range(self.nsec):
            s = so + i * 40
            nm = b[s:s + 8].rstrip(b"\0").decode("latin-1")
            vsize, vaddr, rawsz, rawptr = struct.unpack_from("<IIII", b, s + 8)
            chars = struct.unpack_from("<I", b, s + 36)[0]
            self.secs.append(dict(name=nm, va=vaddr, vs=vsize, rp=rawptr, rs=rawsz,
                                  ch=chars))

    def off2rva(self, off):
        for s in self.secs:
            if s["rp"] <= off < s["rp"] + s["rs"]:
                return s["va"] + (off - s["rp"])
        return None

    def rva2off(self, rva):
        for s in self.secs:
            if s["va"] <= rva < s["va"] + max(s["vs"], s["rs"]):
                o = s["rp"] + (rva - s["va"])
                return o if o < len(self.b) else None
        return None


def main() -> int:
    buf = io.StringIO()

    def p(*a):
        s = " ".join(str(x) for x in a)
        buf.write(s + "\n")
        print(s)

    b = open(PATH, "rb").read()
    pe = PE(b)
    p("ImageBase = 0x%X  节数 %d" % (pe.imagebase, pe.nsec))
    for s in pe.secs:
        p("  %-9s va=0x%08X vsize=0x%08X raw=0x%08X rsize=0x%08X ch=0x%08X"
          % (s["name"], s["va"], s["vs"], s["rp"], s["rs"], s["ch"]))

    rva = pe.off2rva(KEY_OFF)
    va = pe.imagebase + rva
    p("\n密钥文件偏移 0x%X -> RVA 0x%X -> VA 0x%X" % (KEY_OFF, rva, va))
    p("\n-- 常量上下文 64 字节前置 + 64 字节本体 --")
    start = KEY_OFF - 64
    p("  @0x%X" % start)
    for i in range(0, 128, 16):
        chunk = b[start + i: start + i + 16]
        asc = "".join(chr(x) if 32 <= x < 127 else "." for x in chunk)
        p("   %08X  %-47s  %s" % (start + i, chunk.hex(" "), asc))

    code_secs = [s for s in pe.secs if s["ch"] & 0x20000000]
    p("\n可执行节: %s" % ", ".join(s["name"] for s in code_secs))

    md = Cs(CS_ARCH_X86, CS_MODE_64)
    md.detail = True
    hits = []
    total = 0
    for s in code_secs:
        data = b[s["rp"]: s["rp"] + s["rs"]]
        base = pe.imagebase + s["va"]
        for ins in md.disasm(data, base):
            total += 1
            for op in ins.operands:
                if op.type == X86_OP_MEM and op.mem.base == X86_REG_RIP:
                    tgt = ins.address + ins.size + op.mem.disp
                    if abs(tgt - va) <= 0x40:
                        hits.append((ins, s["name"], tgt))
                        break
    p("\n反汇编指令数 %d，命中 %d 处引用" % (total, len(hits)))

    text_blob = {s["name"]: (b[s["rp"]: s["rp"] + s["rs"]], pe.imagebase + s["va"])
                 for s in code_secs}

    def show(ins, sec, radius_file=6):
        data, base = text_blob[sec]
        lo = max(0, ins.address - base - 40)
        p("    ...")
        cnt = 0
        for x in md.disasm(data[lo: lo + 80], base + lo):
            mark = " <<<" if abs(x.address - ins.address) < 1 else ""
            p("      %016X  %-24s %s%s" % (x.address, x.bytes.hex(" "), x.mnemonic + " " + x.op_str,
                                           mark))
            cnt += 1
            if cnt > 12:
                break

    for i, (ins, sec, tgt) in enumerate(hits[:24], 1):
        p("\n[%d] %s @0x%X  %s %s   -> 0x%X" % (i, sec, ins.address,
                                                ins.mnemonic, ins.op_str, tgt))
        show(ins, sec)

    os.makedirs(OUT, exist_ok=True)
    open(os.path.join(OUT, "basebiz_xref.txt"), "w", encoding="utf-8").write(buf.getvalue())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
