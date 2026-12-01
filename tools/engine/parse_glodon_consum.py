# -*- coding: utf-8 -*-
"""破解广联达定额库消耗量：建立 token→材料 映射，再解析子目数据.dat 的材料用量。

实测记录结构（人材机数据.dat）：
    \\x00 <len> <名称GBK> <int32 类型> \\x00\\x01\\x00 #1=-1&<token>
子目数据.dat 中同一 token 被引用，其后跟随数值（用量）。
"""
from __future__ import annotations

import glob
import importlib.util
import os
import re
import struct
import sys

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("gi", os.path.join(HERE, "parse_glodon_index.py"))
gi = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gi)

ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out"))
DB = os.path.join(ROOT, "sjms_quota.sqlite")
REC = re.compile(rb"\x00([\x02-\x20])([\xb0-\xf7][\xa1-\xfe]{0,40}?)\x00?\x00?([\x01-\x04])\x00\x00\x00"
                 rb"[\x00-\xff]{0,6}?#1=-?\d+&([A-Za-z0-9+/=]{8,16})")


def build_token_map(dat_path: str) -> dict[str, str]:
    d = open(dat_path, "rb").read()
    m = {}
    for mt in REC.finditer(d):
        try:
            nm = mt.group(2).decode("gbk")
        except UnicodeDecodeError:
            continue
        tok = mt.group(4).decode()
        if nm and len(nm) >= 1:
            m.setdefault(tok, nm)
    return m


def main() -> int:
    idx_files = glob.glob(os.path.join(gi.GSP_ROOT, "*", "数据", "人材机数据.dat"))
    total = 0
    for f in idx_files:
        lib = f.split(os.sep)[-3]
        mp = build_token_map(f)
        print("%-44s token %d" % (lib[:42], len(mp)))
        total += len(mp)
        if lib.startswith("江西省房屋建筑"):
            for k, v in list(mp.items())[:5]:
                print("    %-14s %s" % (k, v))
    print("合计 token %d" % total)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
