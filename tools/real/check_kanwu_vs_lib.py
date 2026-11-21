# -*- coding: utf-8 -*-
r"""勘误表 × 库内基价 逐条对账（抽查）。
勘误表来源：samples\规范参考\NAS\2004年消耗量定额勘误表.xls（NAS 原件副本）
只读三个库。
"""
import datetime
import sqlite3
import sys
from pathlib import Path

SJMS = Path(r"D:\dsh\计价软件\out\sjms_quota.sqlite")
GLD = Path(r"D:\dsh\计价软件\out\gld.sqlite")

# (sheet, 页码, 定额编号, 部位, 误, 正)  —— 只取「基价」行为主的硬条
CASES = [
    ("04建筑上", "218", "A4-105", "基价", 3489.13, 2651.32),
    ("04建筑上", "236", "A4-155", "基价", 59.89, 145.67),
    ("04建筑上", "236", "A4-156", "基价", 56.17, 141.95),
    ("04建筑上", "433", "A7-22", "基价", 1524.51, 1468.76),
    ("04建筑上", "433", "A7-23", "基价", 2850.89, 2758.78),
    ("04建筑下", "8", "A8-5", "基价", 6305.26, 5532.61),
    ("04建筑下", "48", "A8-143", "基价", 3653.00, 3611.01),
    ("04装饰", "14", "B1-15", "基价", 2849.13, 1139.96),
    ("04装饰", "24", "B1-52", "基价", 6228.76, 6804.96),
    ("04装饰", "219", "B3-49", "基价", 4062.34, 4180.26),
    ("04装饰", "415", "B4-303", "基价", 97.03, 51.81),
]


def open_ro(p: Path):
    return sqlite3.connect(f"file:{p.as_posix()}?mode=ro", uri=True)


def cols(cur, t):
    return [r[1] for r in cur.execute(f"PRAGMA table_info({t})")]


def main() -> int:
    print(f"RUN_AT={datetime.datetime.now():%Y-%m-%d %H:%M:%S}")

    con = open_ro(SJMS)
    cur = con.cursor()
    tables = [r[0] for r in cur.execute("select name from sqlite_master where type='table'")]
    print(f"SJMS_TABLES={tables}")
    if "quota" in tables:
        c = cols(cur, "quota")
        print(f"quota cols={c}")
        rows = list(cur.execute("select * from quota limit 2"))
        for r in rows:
            print(f"   sample={r}")

    print("\n=== sjms_quota.quota 按编号查（编号字段自动识别）===")
    c = cols(cur, "quota")
    code_col = next((x for x in c if x in ("quota_code", "code", "编号")), None)
    price_col = next((x for x in c if x in ("base_price", "price", "基价")), None)
    name_col = next((x for x in c if x in ("quota_name", "name", "名称")), None)
    lib_col = next((x for x in c if x in ("lib", "quota_lib", "source")), None)
    print(f"code={code_col} price={price_col} name={name_col} lib={lib_col}")
    for sh, pg, code, part, wrong, right in CASES:
        got = []
        if code_col and price_col:
            for cc in (code, code.replace("-", "—"), code.replace("-", "－")):
                got += list(cur.execute(
                    f"select {lib_col or 'null'}, {code_col}, {price_col}, {name_col or 'null'} "
                    f"from quota where {code_col}=?", (cc,)))
        verdict = "库内无此编号"
        for lib, cd, pr, nm in got:
            if pr is None:
                v = "库内有行但基价空"
            elif abs(float(pr) - right) < 0.005:
                v = "已按勘误（正）"
            elif abs(float(pr) - wrong) < 0.005:
                v = "未勘误（仍为误值）"
            else:
                v = f"第三值 {pr}"
            verdict = f"lib={lib} 库内={pr} → {v}"
            break
        print(f"   {code:<9} 勘误 {wrong:>9} → {right:>9} ｜ {verdict}")
    con.close()

    print("\n=== gld.sqlite 2004 序列里的同名编号（若有）===")
    con2 = open_ro(GLD)
    cur2 = con2.cursor()
    t2 = [r[0] for r in cur2.execute("select name from sqlite_master where type='table'")]
    print(f"GLD_TABLES={t2}")
    for t in t2:
        c2 = cols(cur2, t)
        if any(x in c2 for x in ("code", "quota_code")):
            print(f"   [{t}] cols={c2}")
    con2.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
