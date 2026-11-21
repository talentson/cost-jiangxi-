# -*- coding: utf-8 -*-
"""从 GBQ4/GCCP 的旧序列定额库（2004 序列等）解析子目名称+单位（明文 GBK）。

适用：园林 2006、市政 2006 等 `数据\\子目数据*.dat` 为明文的库。
编号在 `子目索引.GSP` 是密文，用 `<版次>-序号` 占位。

用法：
    python tools/engine/parse_gbq_old_quota.py --lib "江西省市政工程预算定额及单位估价表(2006)" --book 市政2006
"""
from __future__ import annotations

import argparse
import glob
import os
import re
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")

ROOTS = [
    r"D:/Program Files/Glodon/数据库30.0/江西/定额库",
    r"D:/Program Files (x86)/GrandSoft/数据库/江西/定额库",
]
DB = r"D:/dsh/计价软件/out/sjms_quota.sqlite"
UNIT = re.compile(r"^(10|100|1000)?(m|m2|m3|㎡|m²|m³|km|t|kg|个|座|处|套|台|组|根|株|棵|只|条|块|樘|次|项|元)$")
NAME = re.compile(r"[\u4e00-\u9fff][\u4e00-\u9fff\w\s（）()、，,~\-]{2,40}")


def dat_files(lib: str) -> list[str]:
    out = []
    for root in ROOTS:
        pat = os.path.join(root, "*", "定额库", lib, "数据", "子目数据*.dat")
        out.extend(sorted(glob.glob(pat)))
        pat2 = os.path.join(root, "*", "定额库", lib, "数据", "子目数据.dat")
        out.extend(sorted(glob.glob(pat2)))
    return list(dict.fromkeys(out))


def parse_file(path: str, seen: set[tuple[str, str]]) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    b = open(path, "rb").read()
    for seg in b.split(b"\x00"):
        txt = seg.decode("gb18030", "ignore")
        m = NAME.search(txt)
        if not m:
            continue
        name = m.group(0).strip()
        if re.search(r"[\x00-\x1f]", name):
            name = re.split(r"[\x00-\x1f]+", name)[-1].strip()
        unit = ""
        if b"\x04" in seg:
            unit = seg.rsplit(b"\x04", 1)[-1].decode("gb18030", "ignore").strip()[:10]
        if len(re.findall(r"[\u4e00-\u9fff]", name)) < 2 or len(name) > 60:
            continue
        if not UNIT.match(unit or ""):
            continue
        if re.search(r"[A-Za-z]", name):
            continue
        if not re.search(r"[\u4e00-\u9fff]{2,}", name):
            continue
        key = (name, unit)
        if key in seen:
            continue
        seen.add(key)
        out.append((name, unit))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--lib", required=True)
    ap.add_argument("--book", required=True)
    a = ap.parse_args()
    files = dat_files(a.lib)
    if not files:
        print("未找到数据文件：", a.lib)
        return 2
    seen: set[tuple[str, str]] = set()
    rows: list[tuple[str, str]] = []
    for f in files:
        rows.extend(parse_file(f, seen))
    con = sqlite3.connect(DB)
    con.execute("DELETE FROM quota_book_ocr WHERE 书=?", (a.book,))
    con.executemany(
        "INSERT INTO quota_book_ocr(书,册,页,编号,名称,单位) VALUES (?,'',0,?,?,?)",
        [(a.book, "%s-%04d" % (a.book, i + 1), n, u) for i, (n, u) in enumerate(rows)])
    con.commit()
    con.close()
    print("%s 入库 %d 条（源文件 %d 个）；示例 %s"
          % (a.book, len(rows), len(files), rows[:2]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
