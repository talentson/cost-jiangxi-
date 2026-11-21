# -*- coding: utf-8 -*-
"""江西市政 2006：D 系编号 ↔ sjms 数字章号 对账

结论（2026-11-19 实测）
-----------------------
**D 系编号 = 「D」+ 数字章号，1:1，不需要查表。**

    勘误说明「D8-117为底盘，D8-118为卡盘」↔ sjms szde08 的 8-117=底盘安装、8-118=卡盘安装
    gld norm_item「江西省市政工程预算定额及单位估价表(2006)」D8-1 = 杆上安装变压器,
        容量50KV·A 以下 ↔ sjms szde08 的 8-1 完全同名

所以先前用 D 号去比 sjms 数字编号得到的「库缺」结论，是**两套编号互比**造成的假差异。

名称差异几乎全部来自全角/半角符号（~ ≈ ～、* ≈ ×、()≈（）），不是内容差异。

用法
----
    python tools/import_/recon_2006_dcode.py
    python tools/import_/recon_2006_dcode.py --csv out/sz2006_修复_20261119/对账_D系数字章.csv
"""
from __future__ import annotations

import argparse
import csv
import re
import sqlite3
import sys
from pathlib import Path

GLD = Path(r"D:\dsh\计价软件\out\gld.sqlite")
SJ = Path(r"D:\dsh\计价软件\out\sz2006_修复_20261119\szdes_编号名称.csv")
BOOK_KEY = "%市政%2006%"


def norm(s: str) -> str:
    """把全角/半角与空白归一，只用于比较，不改输出。"""
    for a, b in (("~", "～"), ("*", "×"), ("（", "("), ("）", ")"),
                 ("，", ","), ("：", ":"), ("［", "["), ("］", "]")):
        s = s.replace(a, b)
    return re.sub(r"\s+", "", s)


def load_sjms():
    out = {}
    if not SJ.exists():
        return out
    for r in csv.DictReader(SJ.open(encoding="utf-8-sig")):
        out.setdefault(r["编号"], r["名称"])
    return out


def load_gld():
    db = sqlite3.connect("file:%s?mode=ro" % GLD.as_posix(), uri=True)
    rows = db.execute(
        "select code, name from norm_item where book like ?", (BOOK_KEY,)
    ).fetchall()
    db.close()
    return {c: n for c, n in rows}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default="")
    a = ap.parse_args(argv)

    sj = load_sjms()
    gl = load_gld()
    if not sj or not gl:
        print("缺输入：sjms=%d gld=%d" % (len(sj), len(gl)))
        return 2

    print("gld 市政2006 %d 条 ｜ sjms 数字章 %d 条" % (len(gl), len(sj)))
    print("%-4s %6s %6s %8s %8s %8s" % ("章", "gld", "sjms", "同号", "同名", "同名率"))
    tot = {"g": 0, "s": 0, "same_no": 0, "same_name": 0}
    detail = []
    for ch in range(1, 10):
        g = {c: n for c, n in gl.items() if re.fullmatch(r"D%d-\d+" % ch, c)}
        s = {c: n for c, n in sj.items() if re.fullmatch(r"%d-\d+" % ch, c)}
        same_no = sum(1 for c in g if c[1:] in s)
        same_nm = sum(1 for c, n in g.items() if c[1:] in s and norm(s[c[1:]]) == norm(n))
        tot["g"] += len(g); tot["s"] += len(s)
        tot["same_no"] += same_no; tot["same_name"] += same_nm
        rate = ("%.0f%%" % (100 * same_nm / len(g))) if g else "-"
        print("%-4d %6d %6d %8d %8d %8s" % (ch, len(g), len(s), same_no, same_nm, rate))
        for c, n in g.items():
            t = sj.get(c[1:])
            if t is None:
                detail.append((ch, c, n, "", "sjms无此号"))
            elif norm(t) != norm(n):
                detail.append((ch, c, n, t, "名称不同"))
    print("-" * 50)
    print("合计 %6d %6d %8d %8d %7.1f%%" % (
        tot["g"], tot["s"], tot["same_no"], tot["same_name"],
        100 * tot["same_name"] / max(tot["g"], 1)))

    if a.csv:
        p = Path(a.csv)
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(["章", "D编号", "gld名称", "sjms名称", "差异类型"])
            w.writerows(detail)
        print("\n差异明细 %d 行 → %s" % (len(detail), p))
    print("\n判据：D 编号去掉前缀 D 必须能在 sjms 找到同号；名称差异只允许全角/半角符号级")
    return 0


if __name__ == "__main__":
    sys.exit(main())
