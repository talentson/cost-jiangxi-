# -*- coding: utf-8 -*-
"""旧序列定额库：解析 名称/单位/**基价**（dat 内 8 字节 double），写入生产链。

存在意义：神机妙算库 sz2006/yl2006 的基价为 0、名称加密，旧序列 dat 是唯一可得的真实基价来源。

用法：
    python tools/engine/parse_old_quota_price.py --lib "<库名>" --book 市政2006
"""
from __future__ import annotations

import argparse
import glob
import os
import re
import sqlite3
import struct
import sys

sys.stdout.reconfigure(encoding="utf-8")

ROOTS = [r"D:/Program Files/Glodon/数据库30.0/江西/定额库",
         r"D:/Program Files (x86)/GrandSoft/数据库/江西/定额库"]
DB = r"D:/dsh/计价软件/out/sjms_quota.sqlite"
NAME_UNIT = re.compile(rb"([\x81-\xfe][^\x00]{2,60}?)[\x02\x04\x05]([^\x00]{1,12})\x00")

PATTERNS = [
    # P1：name \x04 unit \x00 ff*4 double（市政2006/园林2006/轨道/养护）
    re.compile(rb"([\x81-\xfe][^\x00\x02\x04\x05]{2,80})\x04([^\x00]{1,12})\x00"
               rb"\xff\xff\xff\xff(.{8})", re.S),
    # P2：name \x05 ascii-unit \x02 .. \x00+ double（市政2002 等）
    re.compile(rb"([\x81-\xfe][^\x00\x02\x04\x05]{2,60})\x05([\x20-\x7e]{1,10})\x02"
               rb"[^\x00]{0,6}\x00{1,3}(.{8})", re.S),
    # P3：name \x02 unit \x00 ff*4 double（安装2004 等）
    re.compile(rb"([\x81-\xfe][^\x00\x02\x04\x05]{2,80})\x02([^\x00]{1,12})\x00"
               rb"\xff\xff\xff\xff(.{8})", re.S),
]
CTRL = re.compile(r"[\x00-\x1f\x7f]")


def dat_files(lib: str) -> list[str]:
    out = []
    for root in ROOTS:
        out += sorted(glob.glob(os.path.join(root, "*", "定额库", lib, "数据", "子目数据*.dat")))
    return list(dict.fromkeys(out))


def clean(text: str) -> str:
    t = CTRL.sub("", text or "")
    m = re.search(r"[\u4e00-\u9fff]", t)
    if not m:
        return ""
    t = re.sub(r"^[^\u4e00-\u9fff]+", "", t[m.start():])
    return t.strip(" ,，、.!！·:：;；")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--lib", required=True)
    ap.add_argument("--book", required=True)
    a = ap.parse_args()
    files = dat_files(a.lib)
    if not files:
        print("未找到 dat：", a.lib)
        return 2
    def scan_offset(blob: bytes) -> dict[tuple[str, str], float]:
        """兜底策略：名称+单位之后 48 字节内第一个合理 double 视为基价。"""
        cur: dict[tuple[str, str], float] = {}
        for m in NAME_UNIT.finditer(blob):
            name = clean(m.group(1).decode("gb18030", "ignore"))
            unit = CTRL.sub("", m.group(2).decode("gb18030", "ignore")).strip()[:10]
            if len(re.findall(r"[\u4e00-\u9fff]", name)) < 3 or len(name) > 60:
                continue
            tail = blob[m.end(): m.end() + 48]
            for off in range(0, 41):
                if off + 8 > len(tail):
                    break
                try:
                    v = struct.unpack("<d", tail[off:off + 8])[0]
                except Exception:
                    break
                if 0.01 <= v < 1e6:
                    cur.setdefault((name, unit), round(v, 2))
                    break
        return cur

    # 逐个模式试，取「有效价（0<价<1e6）条数」最多的那一版
    best: dict[tuple[str, str], float] = {}
    best_hits = -1
    raw = [(f, open(f, "rb").read()) for f in files]
    for pat in PATTERNS:
        cur: dict[tuple[str, str], float] = {}
        hits = 0
        for _f, b in raw:
            for m in pat.finditer(b):
                name = clean(m.group(1).decode("gb18030", "ignore"))
                unit = CTRL.sub("", m.group(2).decode("gb18030", "ignore")).strip()[:10]
                try:
                    price = struct.unpack("<d", m.group(3))[0]
                except Exception:
                    continue
                if len(re.findall(r"[\u4e00-\u9fff]", name)) < 3 or len(name) > 60:
                    continue
                if not (0 < price < 1e6):
                    continue
                hits += 1
                key = (name, unit)
                if key not in cur or (cur[key] == 0 and price):
                    cur[key] = round(price, 2)
        if hits > best_hits:
            best, best_hits = cur, hits
    # 兜底：偏移扫描（对付版式变体）
    scan: dict[tuple[str, str], float] = {}
    for _f, b in raw:
        for k, v in scan_offset(b).items():
            scan.setdefault(k, v)
    if len(scan) > best_hits:
        best, best_hits = scan, len(scan)
    rows = sorted(best.items())
    if not rows:                       # 解析不出内容时不动原表，避免清空既有数据
        print("%s：解析 0 条，保留原表不动" % a.book)
        return 3
    con = sqlite3.connect(DB)
    con.execute("""CREATE TABLE IF NOT EXISTS quota_book_price(
        书 TEXT, 名称 TEXT, 单位 TEXT, 基价 REAL)""")
    con.execute("DELETE FROM quota_book_price WHERE 书=?", (a.book,))
    con.executemany("INSERT INTO quota_book_price VALUES (?,?,?,?)",
                    [(a.book, n, u, p) for (n, u), p in rows])
    con.commit()
    withp = sum(1 for (_, _), p in best.items() if p > 0)
    print("%s：%d 条，有基价 %d 条；示例 %s"
          % (a.book, len(rows), withp, rows[:2]))
    con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
