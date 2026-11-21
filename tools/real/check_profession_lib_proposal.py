# -*- coding: utf-8 -*-
r"""独立核 A 档映射建议表（01 §47.7）：章节前缀 → 行数/可用数/样例基价。
口径：可用 = 编号非空 且 基价>0 且 名称含汉字 且 名称不是 J基价/台班 标记行。
只读 out\sjms_quota.sqlite。
"""
import datetime
import re
import sqlite3
import sys
from pathlib import Path

DB = Path(r"D:\dsh\计价软件\out\sjms_quota.sqlite")

# (专业键, 库, 章节前缀)
PROPOSAL = [
    ("桩基工程", "tj2005", "A2-"),
    ("金属结构制作安装工程", "tj2005", "A6-"),
    ("混凝土木构件制作安装工程", "tj2005", "A4-"),
    ("混凝土木构件制作安装工程(木作)", "tj2005", "A5-"),
    ("人工大型土石方工程", "tj2005", "A1-"),
    ("机械大型土石方工程", "tj2005", "A1-"),
]
HAN = re.compile(r"[\u4e00-\u9fff]")


def usable(name, base, code):
    if not code:
        return False
    if base is None or float(base) <= 0:
        return False
    n = name or ""
    if not HAN.search(n):
        return False
    if n.strip() in ("J基价", "台班") or "J基价" in n:
        return False
    return True


def main() -> int:
    print(f"RUN_AT={datetime.datetime.now():%Y-%m-%d %H:%M:%S}")
    con = sqlite3.connect(f"file:{DB.as_posix()}?mode=ro", uri=True)
    cur = con.cursor()
    print(f"{'专业键':<34}{'库':<8}{'章':<6}{'总行':>6}{'可用':>6}  样例")
    seen = set()
    for prof, lib, prefix in PROPOSAL:
        rows = list(cur.execute(
            "select 编号, 名称, 基价 from quota where 库=? and 编号 like ?",
            (lib, prefix + "%")))
        ok = [r for r in rows if usable(r[1], r[2], r[0])]
        sample = ""
        if ok:
            c, n, b = sorted(ok, key=lambda x: x[0])[0]
            sample = f"{c} {str(n)[:22]} {b}"
        print(f"{prof:<34}{lib:<8}{prefix:<6}{len(rows):>6}{len(ok):>6}  {sample}")
        seen.add(prefix)

    print("\n=== A1 章内人工/机械交错核查（按 50 条分段看主导词）===")
    rows = list(cur.execute(
        "select 编号, 名称, 基价 from quota where 库='tj2005' and 编号 like 'A1-%' "
        "order by 记录号"))
    print(f"A1 总行={len(rows)}  可用={sum(1 for r in rows if usable(r[1], r[2], r[0]))}")

    def tag(n):
        n = n or ""
        for kw in ("人工", "挖掘机", "铲运机", "装载机", "自卸汽车", "打眼爆破", "桩"):
            if kw in n:
                return kw
        return "其它"

    seg = {}
    for i, (c, n, b) in enumerate(rows):
        k = i // 50 * 50
        seg.setdefault(k, {})
        t = tag(n)
        seg[k][t] = seg[k].get(t, 0) + 1
    for k in sorted(seg):
        parts = " ｜ ".join(f"{t}={v}" for t, v in sorted(seg[k].items(), key=lambda x: -x[1]))
        print(f"  A1 第 {k:>3}~{k+49:>3} 条: {parts}")

    print("\n=== 两个大型土石方专业的工程排污费率（Ratio802）===")
    con2 = sqlite3.connect(
        f"file:{(DB.parent / 'gld_derived.sqlite').as_posix()}?mode=ro", uri=True)
    for prof in ("人工大型土石方工程", "机械大型土石方工程"):
        rr = list(con2.execute(
            "select specialty, ratio_name, rate, count(*) from fee_rate_2004 "
            "where specialty=? and ratio_name='工程排污费' group by rate", (prof,)))
        print(f"  {prof}: {rr}")
    con2.close()
    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
