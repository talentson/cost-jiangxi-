# -*- coding: utf-8 -*-
"""完整解包 GSP：扫描全部 zlib 流，导出明文并统计结构（只读）。

GSP 头 = b'\\rGSPModel File' + u32 ver + u32 size + 偏移...，其后为多个
zlib 流；每块解压后含 _DB_SCHEMA_ / _DATA_STREAM_ 标记与 UTF-16LE 字符串。
输出：_recon/gsp_unpack/<name>.bin  与 _recon/gsp_unpack.txt
"""
from __future__ import annotations

import io
import os
import re
import sys
import zipfile
import zlib

sys.stdout.reconfigure(encoding="utf-8")

OUTDIR = r"D:\dsh\计价软件\_recon\gsp_unpack"
OUTTXT = r"D:\dsh\计价软件\_recon\gsp_unpack.txt"

SOURCES = [
    (r"D:\dsh\_tmp\gccp_pilot\未命名ZZ_测试_可删除.GBQ7",
     ["GSPFiles/Bid.GSP", "GSPFiles/BidEditorGBQ.GSP", "GSPFiles/FuncData.GSP"]),
    (r"D:\广联达工程备份\WorkCopy\未命名.GBQ6",
     ["GSPFiles/Bid.GSP", "GSPFiles/FuncData.GSP"]),
]


def scan_streams(d: bytes):
    """返回 [(offset, 解压字节, 消耗长度)]。"""
    out = []
    i = 0
    n = len(d)
    while i < n - 8:
        if d[i] in (0x78,) and d[i + 1] in (0x01, 0x9C, 0xDA):
            try:
                o = zlib.decompressobj()
                r = o.decompress(d[i:])
                if r and len(r) >= 32:
                    used = len(d) - i - len(o.unused_data)
                    out.append((i, r, used))
                    i += max(used, 2)
                    continue
            except Exception:
                pass
        i += 1
    return out


def u16_strings(b: bytes, minlen: int = 3):
    """提取 UTF-16LE 可打印串。"""
    res = []
    cur = []
    for k in range(0, len(b) - 1, 2):
        lo, hi = b[k], b[k + 1]
        if hi == 0 and 0x20 <= lo < 0x7F:
            cur.append(chr(lo))
        elif hi in (0x4E, 0x5B, 0x8B, 0x90, 0x9A, 0x67, 0x6D, 0x76, 0x8D) or \
                0x20 <= hi <= 0x9F:
            try:
                ch = b[k:k + 2].decode("utf-16-le")
                if ch.isprintable():
                    cur.append(ch)
                else:
                    if len(cur) >= minlen:
                        res.append("".join(cur))
                    cur = []
            except Exception:
                if len(cur) >= minlen:
                    res.append("".join(cur))
                cur = []
        else:
            if len(cur) >= minlen:
                res.append("".join(cur))
            cur = []
    if len(cur) >= minlen:
        res.append("".join(cur))
    return res


def main() -> int:
    buf = io.StringIO()

    def p(*a):
        s = " ".join(str(x) for x in a)
        buf.write(s + "\n")
        print(s)

    os.makedirs(OUTDIR, exist_ok=True)

    for src, names in SOURCES:
        if not os.path.isfile(src):
            p("缺失 %s" % src)
            continue
        z = zipfile.ZipFile(src)
        for name in names:
            try:
                d = z.read(name)
            except Exception:
                continue
            tag = "%s__%s" % (os.path.basename(src).replace(".", "_"),
                              name.replace("/", "_"))
            p("\n" + "=" * 70)
            p("%s :: %s  %d 字节" % (os.path.basename(src), name, len(d)))
            p("=" * 70)
            streams = scan_streams(d)
            total = sum(len(r) for _, r, _ in streams)
            p("  zlib 流 %d 个，解压合计 %d 字节" % (len(streams), total))
            blob = b"".join(r for _, r, _ in streams)
            fp = os.path.join(OUTDIR, tag + ".bin")
            open(fp, "wb").write(blob)

            marks = {}
            for m in (b"_DB_SCHEMA_", b"_DATA_STREAM_", b"_TABLE_", b"_INDEX_"):
                marks[m] = blob.count(m)
            p("  标记: " + ", ".join("%s×%d" % (k.decode(), v) for k, v in marks.items()))

            strs = u16_strings(blob)
            seen = []
            for s in strs:
                if s not in seen:
                    seen.append(s)
            p("  UTF-16LE 唯一串 %d 个" % len(seen))
            for s in seen[:40]:
                p("     %s" % s)

    open(OUTTXT, "w", encoding="utf-8").write(buf.getvalue())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
