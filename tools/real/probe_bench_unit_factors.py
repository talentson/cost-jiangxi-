# -*- coding: utf-8 -*-
r"""取 10 个基准算例取样编号的单位系数（实测，不猜），供基准对照归因用。
只读 out\sjms_quota.sqlite。
"""
import datetime
import sqlite3
import sys
from pathlib import Path

DB = Path(r"D:\dsh\计价软件\out\sjms_quota.sqlite")
# (专业, 取样编号, 预期库)
CASES = [
    ("建筑工程", "A1-1", "tj2005"),
    ("装饰工程", "3-275", "zs2005"),
    ("安装工程", "C1-455", "az2005"),
    ("园林绿化工程", "231", "yl2006"),
    ("桩基工程", "A2-10", "tj2005"),
    ("金属结构制作安装工程", "A6-126", "tj2005"),
    ("混凝土木构件制作安装工程", "A4-1", "tj2005"),
    ("人工大型土石方工程", "A1-1", "tj2005"),
    ("机械大型土石方工程", "A1-100", "tj2005"),
]


def main() -> int:
    print(f"RUN_AT={datetime.datetime.now():%Y-%m-%d %H:%M:%S}")
    con = sqlite3.connect(f"file:{DB.as_posix()}?mode=ro", uri=True)
    cur = con.cursor()
    print(f"{'专业':<26}{'取样':<10}{'预期库':<10}{'实际库':<10}{'单位':<6}{'系数':>10}")
    for prof, no, lib in CASES:
        rows = list(cur.execute(
            "select 库, 单位, 单位系数, 基价 from quota where 编号=?", (no,)))
        if not rows:
            print(f"{prof:<26}{no:<10}{lib:<10}{'(全部库无此编号)':<10}")
            continue
        for l, u, f, p in rows:
            print(f"{prof:<26}{no:<10}{lib:<10}{l:<10}{str(u):<6}{f!r:>10}   基价={p}")
    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
