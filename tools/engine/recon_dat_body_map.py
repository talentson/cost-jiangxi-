# -*- coding: utf-8 -*-
"""解析 人材机数据.dat 记录体，重建 token→名称 映射（只读侦察）。

记录头（实测房建2017）：
    00 | 1B 名称长度 | 名称 GBK/ASCII | 01 00 00 00 00 01 00
记录体内若干块：
    1B 长度 | "#1=-1&<tok>|2=-1&<tok>" 或 "-1&<tok>"
占位符 mHEIK7SBGYc= 视为空引用，不入映射。
输出 _recon/dat_body_map.tsv + dat_body_coverage.txt
"""
from __future__ import annotations

import base64
import os
import re
import struct
import sys
from collections import Counter, defaultdict

sys.stdout.reconfigure(encoding="utf-8")

ROOT = r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2017序列定额\定额库"
BOOKS = {
    "房建": "江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)",
    "市政": "江西省市政工程消耗量定额及统一基价表(2017)",
    "安装": "江西省通用安装工程消耗量定额及统一基价表(2017)",
    "文物": "文物建筑保护工程预算定额(南方地区)(2017)",
}
OUT = r"D:\dsh\计价软件\_recon"
NULL_TOK = "mHEIK7SBGYc="
TOK_RE = re.compile(rb"&([A-Za-z0-9+/]{11}=)")
TAIL = b"\x00\x01\x00"


def try_head(d: bytes, i: int):
    """在 i 处尝试读记录头：00 | len | 名称GBK | i32标志 | 00 01 00。"""
    if i + 2 >= len(d) or d[i] != 0:
        return None
    ln = d[i + 1]
    if ln == 0 or ln > 40 or i + 2 + ln + 7 > len(d):
        return None
    raw = d[i + 2:i + 2 + ln]
    p = i + 2 + ln
    if d[p + 4:p + 7] != TAIL:
        return None
    try:
        name = raw.decode("gbk")
    except UnicodeDecodeError:
        return None
    if not name.strip():
        return None
    return name, p + 7


def parse_book(path: str):
    d = open(path, "rb").read()
    i, n = 0, len(d)
    records = []
    cur_name, cur_start = None, None
    while i < n:
        h = try_head(d, i)
        if h:
            if cur_name is not None:
                records.append((cur_name, cur_start, i))
            cur_name, cur_start = h[0], i
            i = h[1]
            continue
        i += 1
    if cur_name is not None:
        records.append((cur_name, cur_start, n))

    tok2names = defaultdict(set)
    name_counter = Counter()
    for name, a, b in records:
        body = d[a:b]
        toks = TOK_RE.findall(body)
        name_counter[name] += 1
        for t in toks:
            ts = t.decode()
            if ts != NULL_TOK:
                tok2names[ts].add(name)
    return records, tok2names, name_counter


def main() -> int:
    os.makedirs(OUT, exist_ok=True)
    global_map: dict[str, set[str]] = defaultdict(set)
    report = []
    for tag, book in BOOKS.items():
        dat = os.path.join(ROOT, book, "数据", "人材机数据.dat")
        if not os.path.exists(dat):
            report.append("%s MISSING %s" % (tag, dat))
            continue
        records, t2n, nc = parse_book(dat)
        for t, names in t2n.items():
            global_map[t].update(names)
        report.append("%s 记录=%5d 唯一token=%6d 名称=%5d" % (tag, len(records), len(t2n), len(nc)))

    # 写全局映射
    with open(os.path.join(OUT, "dat_body_map.tsv"), "w", encoding="utf-8") as f:
        for t, names in sorted(global_map.items()):
            f.write("%s\t%s\n" % (t, "|".join(sorted(names))))

    # 复测覆盖率：扫描各册 子目数据.dat
    report.append("\n== 子目 token 覆盖率（dat 记录体映射）==")
    for tag, book in BOOKS.items():
        zd = os.path.join(ROOT, book, "数据", "子目数据.dat")
        if not os.path.exists(zd):
            continue
        d = open(zd, "rb").read()
        toks = [t.decode() for t in TOK_RE.findall(d)]
        uniq = set(toks) - {NULL_TOK}
        hit = {t for t in uniq if t in global_map}
        report.append("%s 子目token 唯一=%6d 命中=%6d (%.1f%%)" % (
            tag, len(uniq), len(hit), 100 * len(hit) / max(1, len(uniq))))

    txt = "\n".join(report)
    open(os.path.join(OUT, "dat_body_coverage.txt"), "w", encoding="utf-8").write(txt)
    print(txt)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
