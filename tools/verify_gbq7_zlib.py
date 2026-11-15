# -*- coding: utf-8 -*-
"""GBQ7 zlib 取证：一条命令回放「头字段 → zlib 流 → 解压体 → _DATA_STREAM_」。

用法:
  python verify_gbq7_zlib.py                      # 默认验 模板工程_一般计税
  python verify_gbq7_zlib.py "<某个.GBQ7 路径>"    # 验任意 GBQ

输出: 每个内层 GSP 的
  1) 14 字节魔数 + 4 个 u32 头字段（并验证 B==文件长、C+D-247==文件长）
  2) 内层 base64 段与二进制段边界
  3) zlib 流数量 / 解压字节 / 首流偏移
  4) 解压体头 64 字节
  5) `_DATA_STREAM_` 在解压体中的出现次数：ASCII 与 UTF-16LE 分别统计（关键：它是 UTF-16LE，按 ASCII 搜必然为 0）
"""
import os, sys, re, struct, zlib, base64, tempfile, shutil, zipfile

DEFAULT = r"D:\Program Files\Glodon\GCCP\7.0-X64\Construction\Regions\JiangXi\GYS\模板工程_一般计税.GBQ7"
TAG = "_DATA_STREAM_"

def zlib_streams(b):
    res = []
    for m in re.finditer(rb"\x78[\x01\x9c\xda]", b):
        off = m.start()
        try:
            o = zlib.decompressobj(15)
            out = o.decompress(b[off:]) + o.flush()
            if o.eof and len(out) > 8:
                res.append((off, len(out), out))
        except Exception:
            continue
    return res

def main():
    path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT
    print("GBQ 文件:", path)
    print("存在:", os.path.exists(path), "大小:", os.path.getsize(path) if os.path.exists(path) else "-")
    if not os.path.exists(path):
        return
    z = zipfile.ZipFile(path)
    names = [i.filename for i in z.infolist() if i.file_size]
    print("ZIP 条目 %d 个；加密标志: %s" % (len(z.namelist()), set((i.flag_bits & 1) for i in z.infolist())))
    print("")
    for i in z.infolist():
        if i.file_size == 0 or not i.filename.endswith(".GSP"):
            continue
        d = z.read(i.filename)
        if d[:14] != b"\x0dGSPModel File":
            print("=== %-26s size=%-8d 非 GSPModel File（头=%s）" % (i.filename, len(d), d[:4].hex()))
            continue
        f = [struct.unpack_from("<I", d, 14 + 4 * k)[0] for k in range(4)]
        print("=== %s  size=%d" % (i.filename, len(d)))
        print("    0x00 魔数 14B = %r" % d[:14].decode("latin1"))
        print("    0x0e u32 A = %-8d (0x%x)  ← 头长字段（模板=21，真实 GBQ6=6/11）" % (f[0], f[0]))
        print("    0x12 u32 B = %-8d   B==文件长? %s" % (f[1], f[1] == len(d)))
        print("    0x16 u32 C = %-8d   size-C = %d" % (f[2], len(d) - f[2]))
        print("    0x1a u32 D = %-8d   C+D-247==size? %s" % (f[3], f[2] + f[3] - 247 == len(d)))
        streams = zlib_streams(d)
        print("    zlib 流 = %-4d 解压合计 = %-8d" % (len(streams), sum(s[1] for s in streams)))
        if streams:
            print("    首流偏移 0x%x（该流解出 %d 字节）" % (streams[0][0], streams[0][1]))
            allb = b"".join(s[2] for s in streams)
            print("    解压体头 64B = %s" % allb[:64].hex(" "))
            asc = allb.count(TAG.encode("ascii"))
            u16 = allb.count(TAG.encode("utf-16-le"))
            print("    `%s` 出现: ASCII=%d  UTF-16LE=%d   ← 该串在流内是 UTF-16LE" % (TAG, asc, u16))
            pos = [m.start() for m in re.finditer(re.escape(TAG.encode("utf-16-le")), allb)][:5]
            print("    UTF-16LE 前 5 个偏移 = %s" % pos)
        print("")

if __name__ == "__main__":
    main()
