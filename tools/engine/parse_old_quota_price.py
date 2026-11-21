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
REC = re.compile(
    rb"([\x81-\xfe][^\x00\x02\x04]{2,80})[\x02\x04]([^\x00]{1,12})\x00"
    rb"\xff\xff\xff\xff(.{8})", re.S)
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
    best: dict[tuple[str, str], float] = {}
    for f in files:
        b = open(f, "rb").read()
        for m in REC.finditer(b):
            name = clean(m.group(1).decode("gb18030", "ignore"))
            unit = CTRL.sub("", m.group(2).decode("gb18030", "ignore")).strip()[:10]
            price = struct.unpack("<d", m.group(3))[0]
            if len(re.findall(r"[\u4e00-\u9fff]", name)) < 3 or len(name) > 60:
                continue
            if not (0 <= price < 1e7):
                continue
            key = (name, unit)
            if key not in best or (best[key] == 0 and price):
                best[key] = round(price, 2)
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
