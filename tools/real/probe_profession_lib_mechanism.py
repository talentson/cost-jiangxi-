# -*- coding: utf-8 -*-
r"""PROFESSION_LIB 补映射「够不够」的机制验证（只读）。

背景：`pricing._price_2008` 先查 PROFESSION_LIB，查不到直接 raise；查到后
`_lookup_quota_with_fallback` 会**依次尝试全部 5 个库**。所以「补一条映射」能否接通，
取决于该专业定额编号在 5 个库里是否有价；同时要看跨库同编号会不会静默取错。

用法：python tools\real\probe_profession_lib_mechanism.py
数据源：out\sjms_quota.sqlite（只读）
"""
import sqlite3
import sys

DB = r"out\sjms_quota.sqlite"
LIBS = ("tj2005", "zs2005", "az2005", "sz2006", "yl2006")


def main():
    c = sqlite3.connect("file:%s?mode=ro" % DB.replace("\\", "/"), uri=True)
    print("库清单（quota 表按 库 分组）：")
    for lib, n in c.execute("SELECT 库, COUNT(*) FROM quota GROUP BY 库 ORDER BY 2 DESC"):
        print("   %-8s %d" % (lib, n))

    print("\n跨库同编号（同一个 编号 出现在 >1 个库）：")
    rows = c.execute(
        "SELECT 编号, COUNT(DISTINCT 库), GROUP_CONCAT(DISTINCT 库) "
        "FROM quota GROUP BY 编号 HAVING COUNT(DISTINCT 库) > 1 "
        "ORDER BY 2 DESC LIMIT 15").fetchall()
    total = c.execute(
        "SELECT COUNT(*) FROM (SELECT 编号 FROM quota GROUP BY 编号 "
        "HAVING COUNT(DISTINCT 库) > 1)").fetchone()[0]
    print("   合计 %d 个编号跨库" % total)
    for no, k, libs in rows:
        print("   %-14s %d 库：%s" % (no, k, libs))

    print("\n同一编号跨库时 基价 是否相同（前 10 个）：")
    for no, in c.execute(
            "SELECT 编号 FROM quota GROUP BY 编号 HAVING COUNT(DISTINCT 库) > 1 LIMIT 10"):
        vals = c.execute(
            'SELECT 库, "基价", "人工费" FROM quota WHERE 编号=? ORDER BY 库', (no,)).fetchall()
        same = len({(v[1] or "") for v in vals}) == 1
        print("   %-14s %s  %s" % (no, "同价" if same else "**异价**",
                                   " ｜ ".join("%s=%s" % (l, p) for l, p, _ in vals)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
