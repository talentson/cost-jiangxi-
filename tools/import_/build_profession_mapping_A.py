# -*- coding: utf-8 -*-
"""A 档 5 个专业的映射建议表（只读）：章节前缀 / 章首名称 / 样例编号+基价 / 可用条目数。

可用条目口径（与计价测试 2026-11-19 一致）：
  编号非空 且 基价>0 且 名称含汉字 且 名称不含 `J基价`/`台班` 标记
"""
import re
import sqlite3
from pathlib import Path

WS = Path(r"D:\dsh\计价软件")
DB = WS / "out" / "sjms_quota.sqlite"
HAN = re.compile(r"[\u4e00-\u9fff]")

# 专业名 → (目标库, 章节前缀候选)
A_PROFS = [
    ("桩基工程", "tj2005", ["A2"]),
    ("金属结构制作安装工程", "tj2005", ["A6"]),
    ("混凝土木构件制作安装工程", "tj2005", ["A4", "A5"]),
    ("人工大型土石方工程", "tj2005", ["A1"]),
    ("机械大型土石方工程", "tj2005", ["A1"]),
]


def usable(name, price, code):
    if not code or not code.strip():
        return False
    try:
        if float(price or 0) <= 0:
            return False
    except (TypeError, ValueError):
        return False
    if not name or not HAN.search(name):
        return False
    if "J基价" in name or "台班" in name:
        return False
    return True


def chapter_stats(con, lib, prefix):
    rows = con.execute(
        "select 编号, 名称, 单位, 基价 from quota where 库=? and 编号 like ? order by 编号",
        (lib, prefix + "-%")).fetchall()
    ok = [r for r in rows if usable(r[1], r[3], r[0])]
    first = ok[0] if ok else (rows[0] if rows else None)
    return rows, ok, first


def main():
    con = sqlite3.connect(DB.as_uri() + "?mode=ro", uri=True)
    print("=" * 110)
    print("%-24s %-8s %-6s %-22s %-30s %s"
          % ("专业", "目标库", "章前缀", "章首名称", "样例编号+基价", "可用条目/总行"))
    print("-" * 110)
    detail = []
    for prof, lib, prefixes in A_PROFS:
        for p in prefixes:
            rows, ok, first = chapter_stats(con, lib, p)
            if not rows:
                print("%-24s %-8s %-6s （该章不存在）" % (prof, lib, p))
                continue
            fn = (first[0] if first else "")
            fname = (first[1] or "")[:20] if first else ""
            fprice = first[3] if first else ""
            print("%-24s %-8s %-6s %-22s %-30s %d/%d"
                  % (prof, lib, p, fname, "%s 基价=%s" % (fn, fprice), len(ok), len(rows)))
            detail.append((prof, lib, p, fname, fn, fprice, len(ok), len(rows)))
    print()
    print("=" * 110)
    print("各章可用条目 Top3 样例（给引擎核对口径用）")
    for prof, lib, p in [(a[0], a[1], a[2]) for a in A_PROFS]:
        pass
    seen = set()
    for prof, lib, p, fname, fn, fprice, nok, nrow in detail:
        if p in seen:
            continue
        seen.add(p)
        rows, ok, _ = chapter_stats(con, lib, p)
        print("  [%s] %s 章 可用 %d/%d" % (p, fname, nok, nrow))
        for r in ok[:3]:
            print("      %-10s %-30s 单位=%-5s 基价=%s" % (r[0], (r[1] or "")[:28], r[2] or "—", r[3]))
    con.close()
    return 0


if __name__ == "__main__":
    import os
    os.environ.setdefault("PYTHONUTF8", "1")
    raise SystemExit(main())
