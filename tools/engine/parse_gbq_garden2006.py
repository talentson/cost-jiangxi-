# -*- coding: utf-8 -*-
"""从 GBQ4 定额库解析「江西省园林工程消耗量定额及单位估价表(2006)」的子目名称/单位。

来源：`数据库\\江西\\定额库\\江西2004序列定额\\定额库\\江西省园林工程消耗量定额及单位估价表(2006)\\数据\\子目数据1.dat`
记录形如：<二进制头><GBK 名称>\\x04<GBK 单位>\\x00，名称与单位均为明文。

注意：该库的「编号」在 子目索引.GSP 内且是密文，故这里只提取 名称+单位，
编号用 `2006-序号` 占位（推荐匹配只用名称与单位）。
"""
from __future__ import annotations

import os
import re
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")

DATS = [
    (r"D:/Program Files/Glodon/数据库30.0/江西/定额库/江西2004序列定额/定额库/"
     r"江西省园林工程消耗量定额及单位估价表(2006)/数据/子目数据.dat"),
    (r"D:/Program Files (x86)/GrandSoft/数据库/江西/定额库/江西2004序列定额/定额库/"
     r"江西省园林工程消耗量定额及单位估价表(2006)/数据/子目数据1.dat"),
]
DB = r"D:/dsh/计价软件/out/sjms_quota.sqlite"
REC = re.compile(rb"([\x81-\xfe][\x20-\xfe]{2,80}?)\x04([\x20-\x7e\x81-\xfe]{1,12})$")


def parse(paths: list[str] | None = None) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for path in (paths or DATS):
        if not os.path.isfile(path):
            continue
        out.extend(_parse_one(path, seen))
    return out


def _parse_one(path: str, seen: set[tuple[str, str]]) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    b = open(path, "rb").read()
    NAME = re.compile(r"[\u4e00-\u9fff][\u4e00-\u9fff\w\s（）()、，,~\-]{2,40}")
    for seg in b.split(b"\x00"):
        txt = seg.decode("gb18030", "ignore")
        m = NAME.search(txt)
        if not m:
            continue
        name = m.group(0).strip()
        if re.search(r"[\x00-\x1f]", name):      # 名称前混入控制字符 → 取最后一段
            name = re.split(r"[\x00-\x1f]+", name)[-1].strip()
        unit = ""
        if b"\x04" in seg:
            unit = seg.rsplit(b"\x04", 1)[-1].decode("gb18030", "ignore").strip()[:10]
        if len(re.findall(r"[\u4e00-\u9fff]", name)) < 2 or len(name) > 60:
            continue
        if not unit and " " not in name:      # 无单位又无空格 → 多为二进制误解码的噪声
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
    rows = parse()
    con = sqlite3.connect(DB)
    con.execute("DELETE FROM quota_book_ocr WHERE 书='园林2006'")
    con.executemany(
        "INSERT INTO quota_book_ocr(书,册,页,编号,名称,单位) VALUES ('园林2006','',0,?,?,?)",
        [("2006-%04d" % (i + 1), n, u) for i, (n, u) in enumerate(rows)])
    con.commit()
    print("园林2006 入库", len(rows), "条；示例：", rows[:3])
    con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
