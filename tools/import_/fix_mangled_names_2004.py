# -*- coding: utf-8 -*-
"""定点修 `gld.sqlite` 里 2004 序列那 24 条含替换字符 `\\ufffd` 的名称。

不重跑 `extract_gld.py`（会丢非它建的 12 张表）。只做 UPDATE：
  匹配键 = 册 + 编号 + 旧名称（三者同时命中才改，防误伤同编号异名）
  新值   = 派生表（`quota_index_2004.csv`，索引原名）里同册同编号的名称
改前备份、改后复跑三重对账（条数/编号/名称）并统计残留 `\\ufffd`。
"""
import csv
import os
import shutil
import sqlite3
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(os.path.dirname(HERE))
sys.stdout.reconfigure(encoding="utf-8")

GLD = os.path.join(WS, "out", "gld.sqlite")
CSV = os.path.join(WS, "out", "gld_derived_export", "quota_index_2004.csv")
SERIES = "江西2004序列定额"


def main():
    idx = {}
    for r in csv.DictReader(open(CSV, encoding="utf-8-sig")):
        idx[(r["分册"], r["编号"])] = r["名称"]

    con = sqlite3.connect(GLD)
    bad = list(con.execute(
        "select rowid, book, code, name from norm_item where series=? and name like ?",
        (SERIES, "%\ufffd%")))
    print("待修 %d 条" % len(bad))
    fixes, miss = [], []
    for rid, book, code, name in bad:
        new = idx.get((book, code))
        if not new or "\ufffd" in new:
            miss.append((book[:12], code, name))
            continue
        fixes.append((rid, name, new))

    for b, c, n in miss:
        print("  ✗ 派生表里找不到干净名：%s / %s / %r" % (b, c, n))
    if miss:
        print("→ 有对不上的，先不写库")
        return 1

    bak = GLD + ".bak_names24_20261116"
    if not os.path.isfile(bak):
        shutil.copy2(GLD, bak)
        print("备份 → %s" % os.path.basename(bak))
    else:
        print("备份已存在，复用 %s" % os.path.basename(bak))

    for rid, old, new in fixes:
        con.execute("update norm_item set name=? where rowid=? and name=?", (new, rid, old))
    con.commit()
    print("已更新 %d 条" % len(fixes))
    for _rid, old, new in fixes[:3]:
        print("   %r → %r" % (old, new))

    left = con.execute("select count(*) from norm_item where series=? and name like ?",
                       (SERIES, "%\ufffd%")).fetchone()[0]
    total_bad = con.execute("select count(*) from norm_item where name like ?",
                            ("%\ufffd%",)).fetchone()[0]
    print("\n2004 序列残留 \\ufffd：%d 条（应为 0）" % left)
    print("全库其它序列残留 \\ufffd：%d 条（本脚本不动，只报）" % (total_bad - left))

    # 三重对账：按册逐条比（**用 list 不用 dict**——同册内编号会重复，
    # 用 dict 会把重复压掉，条数与编号必然假 ✗）
    per_book = {}
    for r in csv.DictReader(open(CSV, encoding="utf-8-sig")):
        per_book.setdefault(r["分册"], []).append((r["编号"], r["名称"]))
    for book in sorted(per_book):
        recs = per_book[book]
        db = list(con.execute("select code, name from norm_item where series=? and book=?",
                              (SERIES, book)))
        ok_cnt = len(recs) == len(db)
        ok_code = Counter(c for c, _n in recs) == Counter(c for c, _n in db)
        ok_name = Counter(n for _c, n in recs) == Counter(n for _c, n in db)
        print("  %-26s 条数 %s（%d/%d）｜ 编号 %s ｜ 名称 %s"
              % (book[:24], "✓" if ok_cnt else "✗", len(recs), len(db),
                 "✓" if ok_code else "✗", "✓" if ok_name else "✗"))
    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
