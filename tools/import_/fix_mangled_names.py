# -*- coding: utf-8 -*-
"""定点修**任意序列**里含 `\\ufffd` 的名称：原名取自该册 `子目索引.Index`（唯一依据）。

匹配规则（严，不用模糊猜）：
  同册 + 同编号 + 「库内名去 \ufffd 后 == 索引名去空白后」才算命中；命中不了就不改，报出来。
改前备份、改后按册复跑三重对账（条数/编号/名称）。
用法：python tools\\import_\\fix_mangled_names.py 江西2017序列定额
"""
import os
import shutil
import sqlite3
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.stdout.reconfigure(encoding="utf-8")

import extract_quota_index as EI      # 复用已解通的解析器，不另写第二份

GLD = os.path.join(WS, "out", "gld.sqlite")
BASE = os.path.dirname(os.path.dirname(EI.ROOT))      # ...\数据库30.0\江西\定额库（EI.ROOT 硬编码到 2004 那册，不能直接用）


def norm(s):
    return s.replace("\ufffd", "").replace(" ", "").replace("\u3000", "")


def main(series):
    con = sqlite3.connect(GLD)
    bad = list(con.execute(
        "select rowid, book, code, name from norm_item where series=? and name like ?",
        (series, "%\ufffd%")))
    print("序列 %s ｜ 待修 %d 条" % (series, len(bad)))
    if not bad:
        print("无待修，退出")
        return 0

    by_book = {}
    for rid, book, code, name in bad:
        by_book.setdefault(book, []).append((rid, code, name))

    fixes, miss = [], []
    for book, rows in by_book.items():
        idx_path = os.path.join(BASE, series, "定额库", book, "数据", "子目索引.Index")
        if not os.path.isfile(idx_path):
            miss.extend((book, c, n, "无索引文件") for _r, c, n in rows)
            continue
        recs = EI.parse_index(idx_path)
        if recs is None:
            miss.extend((book, c, n, "索引解析失败") for _r, c, n in rows)
            continue
        pool = {}
        for _seq, code, name, _ch in recs:
            pool.setdefault(code, []).append(name)
        for rid, code, name in rows:
            cands = [n for n in pool.get(code, []) if norm(n) == norm(name)]
            if len(cands) != 1:
                miss.append((book, code, name, "候选 %d 个" % len(cands)))
                continue
            fixes.append((rid, name, cands[0]))

    for b, c, n, why in miss:
        print("  ✗ %s / %s / %r —— %s" % (b[:14], c, n, why))
    if miss:
        print("→ 有对不上的，先不写库（不猜）")
        return 1

    bak = GLD + ".bak_names_%s_20261116" % series.replace("序列定额", "")
    if not os.path.isfile(bak):
        shutil.copy2(GLD, bak)
        print("备份 → %s" % os.path.basename(bak))
    for rid, old, new in fixes:
        con.execute("update norm_item set name=? where rowid=? and name=?", (new, rid, old))
    con.commit()
    print("已更新 %d 条：" % len(fixes))
    for _r, old, new in fixes[:3]:
        print("   %r → %r" % (old, new))

    left = con.execute("select count(*) from norm_item where series=? and name like ?",
                       (series, "%\ufffd%")).fetchone()[0]
    print("残留 \\ufffd：%d 条（应为 0）" % left)
    for book in sorted(by_book):
        recs = EI.parse_index(os.path.join(BASE, series, "定额库", book, "数据",
                                           "子目索引.Index"))
        db = list(con.execute("select code, name from norm_item where series=? and book=?",
                              (series, book)))
        print("  %-26s 条数 %s ｜ 编号 %s ｜ 名称 %s"
              % (book[:24],
                 "✓" if len(recs) == len(db) else "✗",
                 "✓" if Counter(r[1] for r in recs) == Counter(c for c, _n in db) else "✗",
                 "✓" if Counter(r[2] for r in recs) == Counter(n for _c, n in db) else "✗"))
    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "江西2017序列定额"))


