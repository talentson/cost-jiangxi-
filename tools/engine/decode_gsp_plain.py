# -*- coding: utf-8 -*-
"""解 GSPModel 明文 XML 里 <a:CompressData>True</a:CompressData> 的 zlib+base64 数据体。

输入：out\fee_plain\*.GSP|*.DJ|*.ZYFY…（dump_fee_plain.py 已转 UTF-8）
输出：out\fee_plain_decoded\<同名>.inner.txt
只读源文件，不改原目录。
"""
import base64
import glob
import os
import re
import zlib

SRC = r"D:\dsh\计价软件\out\fee_plain"
OUT = r"D:\dsh\计价软件\out\fee_plain_decoded"

REC = re.compile(r"<o:Records>([A-Za-z0-9+/=\s]+)</o:Records>")


def try_decode(b64):
    raw = base64.b64decode(re.sub(r"\s+", "", b64))
    for wbits in (15, -15, 31):
        try:
            return zlib.decompress(raw, wbits), wbits
        except Exception:
            continue
    return None, None


def main():
    os.makedirs(OUT, exist_ok=True)
    files = sorted(glob.glob(os.path.join(SRC, "*")))
    n_ok = n_bad = 0
    for path in files:
        text = open(path, encoding="utf-8", errors="replace").read()
        if "CompressData" not in text:
            continue
        m = REC.search(text)
        if not m:
            print("NO_RECORDS %s" % os.path.basename(path))
            n_bad += 1
            continue
        dec, wbits = try_decode(m.group(1))
        base = os.path.basename(path)
        if dec is None:
            print("DECODE_FAIL %-56s payload=%d" % (base, len(m.group(1))))
            n_bad += 1
            continue
        try:
            inner = dec.decode("utf-8")
        except UnicodeDecodeError:
            inner = dec.decode("gb18030", "replace")
        dst = os.path.join(OUT, base + ".inner.txt")
        with open(dst, "w", encoding="utf-8") as f:
            f.write(inner)
        print("OK  %-56s payload=%7d -> %7d bytes wbits=%d head=%r"
              % (base, len(m.group(1)), len(dec), wbits, inner[:80]))
        n_ok += 1
    print("DECODED=%d FAILED=%d" % (n_ok, n_bad))


if __name__ == "__main__":
    main()
