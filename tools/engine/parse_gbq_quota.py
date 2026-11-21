# -*- coding: utf-8 -*-
"""从 GBQ4 定额库（江西 2017 序列）解析专业定额：编号 + 名称 + 单位。

用途：补齐本机 sjms 库里**市政/园林定额名加密**的缺口（sz2006/yl2006 名称不可读），
GBQ4 的 `子目数据*.dat` 是明文 GBK。

格式（实测）：记录头为二进制，随后 `'` + GBK 名称 + 空格 + 一位数字 + `\\x05` + 单位 + `\\x00`；
编号序列在 `子目索引*.Index` 里按同序存放（如 `1-1-1`）。
"""
from __future__ import annotations

import os
import re
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")

BASE = r"D:/Program Files (x86)/GrandSoft/数据库/江西/定额库/江西2017序列定额/定额库"
DB = r"D:/dsh/计价软件/out/sjms_quota.sqlite"
PROF = {
    "市政": "江西省市政工程消耗量定额及统一基价表(2017)",
    "房建": "江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)",
    "安装": "江西省通用安装工程消耗量定额及统一基价表(2017)",
}
REC = re.compile(rb"\x27([^\x00\x05]{3,120})\x05([\x20-\x7e]{1,10})\x00")
TAIL = re.compile(rb"[\x00-\x1f][0-9]?$")
CODE = re.compile(rb"\x05([0-9A-Z]{1,3}(?:-[0-9]{1,3}){1,3})")


def parse_lib(folder: str) -> list[tuple[str, str, str]]:
    data_dir = os.path.join(BASE, folder, "数据")
    if not os.path.isdir(data_dir):
        return []
    dat = None
    for f in sorted(os.listdir(data_dir)):
        if f.startswith("子目数据") and f.endswith(".dat") and not dat:
            dat = os.path.join(data_dir, f)
    if not dat:
        return []
    idx = None
    for f in sorted(os.listdir(data_dir)):
        if f.startswith("子目索引") and f.lower().endswith(".index"):
            idx = os.path.join(data_dir, f)
            break
    codes: list[str] = []
    if idx:
        b = open(idx, "rb").read()
        codes = [m.group(1).decode("ascii", "ignore") for m in CODE.finditer(b)]
    b = open(dat, "rb").read()
    out = []
    seq = 0
    for m in REC.finditer(b):
        raw = TAIL.sub(b"", m.group(1))
        name = raw.decode("gb18030", "ignore").strip()
        if sum(1 for ch in name if "\u4e00" <= ch <= "\u9fff") < 2:
            continue
        unit = m.group(2).decode("ascii", "ignore").strip()
        if len(name) < 2:
            continue
        code = codes[seq] if seq < len(codes) else ""
        seq += 1
        out.append((code, name, unit))
    return out


def main() -> int:
    con = sqlite3.connect(DB)
    con.execute("""CREATE TABLE IF NOT EXISTS quota_gbq(
        专业 TEXT, 编号 TEXT, 名称 TEXT, 单位 TEXT)""")
    con.execute("DELETE FROM quota_gbq")
    total = 0
    for prof, folder in PROF.items():
        rows = parse_lib(folder)
        con.executemany("INSERT INTO quota_gbq VALUES (?,?,?,?)",
                        [(prof, c, n, u) for c, n, u in rows])
        total += len(rows)
        print("%s：%d 条（示例 %s）" % (prof, len(rows), rows[:2]))
    con.commit()
    n = con.execute("SELECT COUNT(*) FROM quota_gbq").fetchone()[0]
    print("入库 quota_gbq 合计", n)
    con.close()
    return 0 if total else 1


if __name__ == "__main__":
    raise SystemExit(main())
