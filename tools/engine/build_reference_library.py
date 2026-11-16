# -*- coding: utf-8 -*-
"""参考库入库 + 留一本书验证：清单(编码+特征) → 历史套法定额子目。

表 bill_quota_ref：清单编码、特征、定额编号、定额名称、含量、来源文件
评测：留一本书（leave-one-book-out），用其余书的参考库按「编码 + 特征相似」检索，
      看能否召回该书清单的真实子目（不参与自身参考）。
"""
from __future__ import annotations

import csv
import io
import os
import sqlite3
import sys

sys.path.insert(0, r"D:\dsh\计价软件")
sys.stdout.reconfigure(encoding="utf-8")

from tools.engine.quota_match import _bigram_jaccard  # noqa: E402

WS = r"D:\dsh\计价软件"
DB = os.path.join(WS, "out", "sjms_quota.sqlite")
CSVP = os.path.join(WS, "out", "bill_quota_map_nas_feat.csv")


def ingest() -> int:
    rows = []
    with io.open(CSVP, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            rows.append((r["清单编码"], r["项目特征"], r["定额编号"], r["定额名称"], r["含量"], r["来源文件"]))
    con = sqlite3.connect(DB)
    cur = con.cursor()
    cur.execute("DROP TABLE IF EXISTS bill_quota_ref")
    cur.execute("""CREATE TABLE bill_quota_ref(
      清单编码 TEXT, 项目特征 TEXT, 定额编号 TEXT, 定额名称 TEXT, 含量 REAL, 来源文件 TEXT)""")
    cur.executemany("INSERT INTO bill_quota_ref VALUES (?,?,?,?,?,?)", rows)
    con.commit()
    con.close()
    print("bill_quota_ref:", len(rows))
    return len(rows)


def evaluate_holdout(min_sim: float = 0.30, top_feat: int = 3) -> None:
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    rows = con.execute("SELECT 清单编码, 项目特征, 定额编号, 来源文件 FROM bill_quota_ref").fetchall()
    con.close()
    books = sorted({r[3] for r in rows})
    total = hit = 0
    per_book = []
    for book in books:
        ref = [r for r in rows if r[3] != book]
        test: dict[tuple[str, str], set[str]] = {}
        for code, feat, quota, src in rows:
            if src != book:
                continue
            test.setdefault((code, feat), set()).add(quota)
        if not test or not ref:
            continue
        b_total = b_hit = 0
        for (code, feat), truth in test.items():
            cands = [r for r in ref if r[0] == code]
            scored = sorted(cands, key=lambda r: -_bigram_jaccard(feat, r[1]))[:top_feat]
            picked = {r[2] for r in scored if _bigram_jaccard(feat, r[1]) >= min_sim}
            b_total += 1
            if picked & truth:
                b_hit += 1
        per_book.append((book, b_hit, b_total))
        total += b_total
        hit += b_hit
    print(f"留一书验证：书 {len(per_book)}，清单 {total}，命中 {hit}，召回率 {hit/max(1,total):.4f}")
    for b, h, t in per_book:
        print(f"  {b[:34]:34s} {h}/{t}")


if __name__ == "__main__":
    ingest()
    evaluate_holdout()
