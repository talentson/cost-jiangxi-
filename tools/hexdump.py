# -*- coding: utf-8 -*-
"""通用十六进制/GBK dump 工具。
用法: python hexdump.py <file> [offset] [len] [--block N]
输出：偏移 + hex + GBK/ASCII 预览；结果同时写 <out>/hex_<name>.txt
"""
import sys, os, re

BASE = r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2017序列定额\定额库\江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)\数据"
OUT = r"D:\dsh\计价软件\_recon"


def vis(b):
    """把字节渲染为可读：GBK 可打印字符保留，其余点"""
    out = []
    s = b.decode("gbk", "replace")
    for ch in s:
        o = ord(ch)
        if ch == "\ufffd":
            out.append(".")
        elif o < 32 or o == 127:
            out.append(".")
        else:
            out.append(ch)
    return "".join(out)


def hexdump(data, base_off=0, block=32):
    lines = []
    for i in range(0, len(data), block):
        chunk = data[i:i + block]
        hx = " ".join("%02x" % c for c in chunk)
        hx = hx.ljust(block * 3 - 1)
        lines.append("%08x  %s  |%s|" % (base_off + i, hx, vis(chunk)))
    return lines


def main():
    if len(sys.argv) < 2:
        print("usage: hexdump.py <file> [offset] [len]")
        return
    path = sys.argv[1]
    off = int(sys.argv[2], 0) if len(sys.argv) > 2 else 0
    ln = int(sys.argv[3], 0) if len(sys.argv) > 3 else 512
    with open(path, "rb") as f:
        f.seek(off)
        data = f.read(ln)
    name = re.sub(r"[^\w.-]", "_", os.path.basename(path))
    lines = ["FILE: %s  size=%d  off=%d len=%d" % (path, os.path.getsize(path), off, len(data))]
    lines += hexdump(data, off)
    os.makedirs(OUT, exist_ok=True)
    op = os.path.join(OUT, "hex_%s.txt" % name)
    with open(op, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    print("\n".join(lines))
    print("written:", op)


if __name__ == "__main__":
    main()
