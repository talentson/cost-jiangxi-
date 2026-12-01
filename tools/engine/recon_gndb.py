# -*- coding: utf-8 -*-
"""解剖 GNDBEngine64.dll（定额库引擎）：导入、关键字符串引用点（只读）。

目标：确认 token 到名称/用量的过程是「查表」还是「解密」。
  1) 导入表：是否依赖 GLDCrypt / GWPBase64 的加解密；
  2) UTF-16LE 文件名字面量（人材机索引 / 人材机数据 / 子目数据）的引用点；
  3) 记录体格式串（-1& / # / |）的引用点；
  4) 内嵌密钥常量。
输出 _recon/gndb.txt
"""
from __future__ import annotations

import io
import os
import struct
import sys

sys.stdout.reconfigure(encoding="utf-8")

from capstone import Cs, CS_ARCH_X86, CS_MODE_64
from capstone.x86 import X86_OP_MEM, X86_REG_RIP

PATH = r"D:\Program Files\Glodon\GCCP\6.0-X64\Construction\16\Core\GNDBEngine64.dll"
OUT = r"D:\dsh\计价软件\_recon"

WATCH = [
    "人材机索引", "人材机数据", "子目数据", "人材机分组数据", "人材机基本数据",
    "子目基本数据", "Index", ".dat", "消耗量", "含量", "用量",
    "-1&", "1=-1&", "|2=-1&", "#1=", "Base64", "DES", "token", "Token",
]
KEYPAT = {
    "c_DefDESKey": bytes.fromhex("ced2cac7c1f5cffe"),
    "GWP16": bytes.fromhex("256c3f2ee9261df6f856099842662399"),
}


class PE:
    def __init__(self, b: bytes):
        self.b = b
        pe = struct.unpack_from("<I", b, 0x3C)[0]
        self.nsec = struct.unpack_from("<H", b, pe + 6)[0]
        optsz = struct.unpack_from("<H", b, pe + 20)[0]
        opt = pe + 24
        magic = struct.unpack_from("<H", b, opt)[0]
        self.imagebase = struct.unpack_from("<Q", b, opt + 24)[0] if magic == 0x20B \
            else struct.unpack_from("<I", b, opt + 28)[0]
        self.ddoff = opt + (112 if magic == 0x20B else 96)
        self.secs = []
        so = opt + optsz
        for i in range(self.nsec):
            s = so + i * 40
            nm = b[s:s + 8].rstrip(b"\0").decode("latin-1")
            vsize, vaddr, rawsz, rawptr = struct.unpack_from("<IIII", b, s + 8)
            chars = struct.unpack_from("<I", b, s + 36)[0]
            self.secs.append(dict(name=nm, va=vaddr, vs=vsize, rp=rawptr, rs=rawsz, ch=chars))

    def rva2off(self, rva):
        for s in self.secs:
            if s["va"] <= rva < s["va"] + max(s["vs"], s["rs"]):
                o = s["rp"] + (rva - s["va"])
                return o if o < len(self.b) else None
        return None

    def off2rva(self, off):
        for s in self.secs:
            if s["rp"] <= off < s["rp"] + s["rs"]:
                return s["va"] + (off - s["rp"])
        return None

    def imports(self):
        imp_rva = struct.unpack_from("<I", self.b, self.ddoff + 8)[0]
        out = {}
        if not imp_rva:
            return out
        o = self.rva2off(imp_rva)
        while o and o + 20 <= len(self.b):
            ilt, _ts, _fc, name_rva, iat = struct.unpack_from("<IIIII", self.b, o)
            if not name_rva:
                break
            no = self.rva2off(name_rva)
            if no is None:
                break
            dll = self.b[no:self.b.find(b"\0", no)].decode("latin-1", "replace")
            fns = []
            t = self.rva2off(ilt or iat)
            if t:
                while t + 8 <= len(self.b):
                    v = struct.unpack_from("<Q", self.b, t)[0]
                    if v == 0:
                        break
                    if v >> 63:
                        fns.append("#ordinal_%d" % (v & 0xFFFF))
                    else:
                        fo = self.rva2off(v & 0x7FFFFFFF)
                        if fo:
                            e = self.b.find(b"\0", fo)
                            nm = self.b[fo + 2:e]
                            fns.append(nm.decode("latin-1", "replace") if nm else
                                       "#ordinal_%d" % struct.unpack_from("<H", self.b, fo)[0])
                    t += 8
            out[dll] = fns
            o += 20
        return out


def main() -> int:
    buf = io.StringIO()

    def p(*a):
        s = " ".join(str(x) for x in a)
        buf.write(s + "\n")
        print(s)

    b = open(PATH, "rb").read()
    pe = PE(b)
    p("GNDBEngine64.dll  %d 字节  ImageBase=0x%X" % (len(b), pe.imagebase))
    for s in pe.secs:
        p("  %-9s va=0x%08X vsize=0x%08X raw=0x%08X rsize=0x%08X ch=0x%08X"
          % (s["name"], s["va"], s["vs"], s["rp"], s["rs"], s["ch"]))

    imp = pe.imports()
    p("\n-- 依赖 %d 个 DLL" % len(imp))
    for dll, fns in sorted(imp.items()):
        tag = ""
        if any(k in dll.lower() for k in ("crypt", "gwp", "gsp", "crypto")):
            tag = "  <<< 密码学相关依赖"
        p("   %-40s %4d 函数%s" % (dll, len(fns), tag))
        if tag:
            for f in fns:
                p("        %s" % f)

    # 找字符串（UTF-16LE 与 ASCII），记录 VA
    targets = {}
    for s in WATCH:
        for enc, tag in (("utf-16-le", "u16"), ("ascii", "a8")):
            try:
                k = s.encode(enc)
            except Exception:
                continue
            st = 0
            cnt = 0
            while True:
                i = b.find(k, st)
                if i < 0:
                    break
                rva = pe.off2rva(i)
                if rva is not None:
                    targets.setdefault(pe.imagebase + rva, []).append("%s/%s" % (s, tag))
                st = i + 1
                cnt += 1
                if cnt >= 4:
                    break

    p("\n-- 关键字符串命中 %d 个地址" % len(targets))
    for va, names in sorted(targets.items())[:40]:
        p("   0x%X  %s" % (va, ", ".join(names)))

    # 反汇编 .text，找引用上述 VA 的指令
    md = Cs(CS_ARCH_X86, CS_MODE_64)
    md.detail = True
    md.skipdata = True  # 关键：遇非法字节继续，否则 disasm 会整体停下
    code = [s for s in pe.secs if s["ch"] & 0x20000000]
    hits = []
    for s in code:
        data = b[s["rp"]: s["rp"] + s["rs"]]
        base = pe.imagebase + s["va"]
        for ins in md.disasm(data, base):
            if ins.id == 0:  # skipdata 的 .byte 伪指令
                continue
            try:
                ops = ins.operands
            except Exception:
                continue
            for op in ops:
                if op.type == X86_OP_MEM and op.mem.base == X86_REG_RIP:
                    tgt = ins.address + ins.size + op.mem.disp
                    if tgt in targets:
                        hits.append((ins, s, tgt, targets[tgt]))
                    break
    p("\n-- 引用指令 %d 条" % len(hits))
    blobs = {s["name"]: (b[s["rp"]: s["rp"] + s["rs"]], pe.imagebase + s["va"]) for s in code}
    for i, (ins, s, tgt, names) in enumerate(hits[:30], 1):
        p("\n[%d] 0x%X  %s %s   -> 0x%X (%s)"
          % (i, ins.address, ins.mnemonic, ins.op_str, tgt, ",".join(names)))
        data, base = blobs[s["name"]]
        lo = max(0, ins.address - base - 24)
        n = 0
        for x in md.disasm(data[lo: lo + 56], base + lo):
            mk = " <<<" if x.address == ins.address else ""
            p("       %016X  %-22s %s%s" % (x.address, x.bytes.hex(" "),
                                            x.mnemonic + " " + x.op_str, mk))
            n += 1
            if n > 8:
                break

    p("\n-- 内嵌密钥常量")
    for nm, k in KEYPAT.items():
        idxs = []
        st = 0
        while True:
            i = b.find(k, st)
            if i < 0:
                break
            idxs.append(hex(i))
            st = i + 1
            if len(idxs) >= 5:
                break
        p("   %-14s %s" % (nm, " ".join(idxs) if idxs else "无"))

    os.makedirs(OUT, exist_ok=True)
    open(os.path.join(OUT, "gndb.txt"), "w", encoding="utf-8").write(buf.getvalue())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
