# -*- coding: utf-8 -*-
"""破解广联达定额库索引（子目索引.Index / 人材机索引.Index）：提取编号 + 名称（GBK 明文）。

记录结构（实测）：int32 序号 → 1字节长度 + 编号(GBK) → '$' → 1字节长度 + 名称(GBK) → 二进制字段
"""
from __future__ import annotations

import glob
import os
import struct
import sys

sys.stdout.reconfigure(encoding="utf-8")
GSP_ROOT = r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2017序列定额\定额库"


def _valid_code(b: bytes) -> bool:
    if not b:
        return False
    try:
        t = b.decode("ascii")
    except UnicodeDecodeError:
        return False
    return all(32 <= ord(c) < 127 for c in t) and any(c.isdigit() for c in t)


def _valid_name(b: bytes) -> bool:
    if len(b) < 4:
        return False
    try:
        t = b.decode("gbk")
    except UnicodeDecodeError:
        return False
    cjk = sum(1 for c in t if "\u4e00" <= c <= "\u9fff")
    return cjk >= 2 and all(ord(c) >= 32 for c in t)


def parse_index(path: str) -> list[dict]:
    """顺序扫描：<len1 编号><len2 名称>，不依赖 int32 序号连续性。"""
    d = open(path, "rb").read()
    out, i, n = [], 0, len(d)
    while i + 6 < n:
        ln1 = d[i]
        if 1 <= ln1 <= 24:
            code = d[i + 1:i + 1 + ln1]
            if _valid_code(code):
                k = i + 1 + ln1
                ln2 = d[k] if k < n else 0
                if 4 <= ln2 <= 160 and k + 1 + ln2 <= n:
                    name = d[k + 1:k + 1 + ln2]
                    if _valid_name(name):
                        out.append({"编号": code.decode("ascii"),
                                    "名称": name.decode("gbk")})
                        i = k + 1 + ln2
                        continue
        i += 1
    return out


def main() -> int:
    files = glob.glob(os.path.join(GSP_ROOT, "*", "数据", "子目索引.Index"))
    total = 0
    for f in files:
        lib = f.split(os.sep)[-4]
        rows = parse_index(f)
        total += len(rows)
        print("%-42s %5d 条" % (lib[:40], len(rows)))
        if rows:
            for r in rows[:2]:
                print("    %-10s %s" % (r["编号"], r["名称"][:40]))
    print("合计 %d 条" % total)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
