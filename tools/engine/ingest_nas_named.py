# -*- coding: utf-8 -*-
"""重建 NAS 金样本（**带清单名称原文**）：bill_quota_map_nas_named。

背景（2026-11-17 实测）：原 bill_quota_map_nas 只有定额侧信息，评测时只能拿
std13 前 9 位名称凑清单名，而前 9 位不唯一对应标准项目名称（原书 010401006001
是「垫层」，std13 给「空斗墙」），把 Top1 从 45% 压到 2.5%。本脚本抽配对时
一并保留原表「项目名称」原文，供 eval_match_gold 直接使用。

只增/重建 bill_quota_map_nas_named 一张表，不动其他表；幂等可重跑。
用法：python tools/engine/ingest_nas_named.py [--glob <dir>]
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import sqlite3
import sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(os.path.dirname(HERE))
if WS not in sys.path:
    sys.path.insert(0, WS)

from tools.engine.extract_nas_pairs import pairs_with_billname_from_book  # noqa: E402

DB = os.path.join(WS, "out", "sjms_quota.sqlite")
TABLE = "bill_quota_map_nas_named"
_HASH_RE = re.compile(r"_[0-9a-f]{8}\.xlsx$", re.I)


def unique_books(folder: str) -> list[str]:
    """同一本书可能有多次转换（带 _hash 后缀），按去 hash 后的名字去重。"""
    if not os.path.isdir(folder):
        return []
    seen: set[str] = set()
    out: list[str] = []
    for fn in sorted(os.listdir(folder)):
        if not fn.lower().endswith(".xlsx") or fn.startswith("~$"):
            continue
        base = _HASH_RE.sub(".xlsx", fn)
        if base in seen:
            continue
        seen.add(base)
        out.append(os.path.join(folder, fn))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--glob", default=os.path.join(WS, "_tmp", "nas_xlsx"))
    ap.add_argument("--no-backup", action="store_true")
    args = ap.parse_args()

    books = unique_books(args.glob)
    print("候选计价书（去重后）：%d 本  目录=%s" % (len(books), args.glob))

    rows: list[tuple[str, str, str, str, float, str]] = []
    skipped: list[tuple[str, str]] = []
    for p in books:
        fn = os.path.basename(p)
        try:
            ps = pairs_with_billname_from_book(p)
        except Exception as e:  # noqa: BLE001
            skipped.append((fn, "读失败：%s" % e))
            continue
        if not ps:
            skipped.append((fn, "无 表-09/附表-11 配对"))
            continue
        for bill, bname, quota, qname, qty in ps:
            rows.append((bill, bname, quota, qname, float(qty), fn))
    print("抽出配对：%d 行 ｜ 清单：%d 个 ｜ 成功书：%d 本 ｜ 跳过：%d 本"
          % (len(rows), len({r[0] for r in rows}), len(books) - len(skipped), len(skipped)))
    for fn, why in skipped:
        print("  SKIP %-60s %s" % (fn, why))
    if not rows:
        print("无数据，未改库")
        return 1

    if not args.no_backup and os.path.isfile(DB):
        bak = os.path.join(WS, "_tmp", "_bak")
        os.makedirs(bak, exist_ok=True)
        dst = os.path.join(bak, "sjms_quota_before_nasnamed.sqlite")
        if not os.path.exists(dst):
            shutil.copy2(DB, dst)
            print("备份 ->", dst)
        else:
            print("备份已存在（不覆盖）->", dst)

    con = sqlite3.connect(DB)
    cur = con.cursor()
    before = [r[0] for r in cur.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'bill_quota_map%' ORDER BY name")]
    had = cur.execute(
        "SELECT count(*) FROM sqlite_master WHERE type='table' AND name=?", (TABLE,)).fetchone()[0]
    old_n = 0
    if had:
        old_n = cur.execute('SELECT count(*) FROM "%s"' % TABLE).fetchone()[0]

    cur.execute('DROP TABLE IF EXISTS "%s"' % TABLE)
    cur.execute("""CREATE TABLE "%s"(
  清单编码 TEXT, 清单名称 TEXT, 定额编号 TEXT, 定额名称 TEXT, 含量 REAL, 来源文件 TEXT)""" % TABLE)
    cur.executemany('INSERT INTO "%s" VALUES (?,?,?,?,?,?)' % TABLE, rows)
    cur.execute('CREATE INDEX IF NOT EXISTS idx_%s ON "%s"(清单编码)' % (TABLE, TABLE))
    con.commit()

    n = cur.execute('SELECT count(*) FROM "%s"' % TABLE).fetchone()[0]
    nb = cur.execute('SELECT count(DISTINCT 清单编码) FROM "%s"' % TABLE).fetchone()[0]
    nn = cur.execute('SELECT count(DISTINCT 来源文件) FROM "%s"' % TABLE).fetchone()[0]
    filled = cur.execute(
        'SELECT count(*) FROM "%s" WHERE COALESCE(清单名称,\'\')<>\'\'' % TABLE).fetchone()[0]
    after = [r[0] for r in cur.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'bill_quota_map%' ORDER BY name")]
    con.close()

    print("改前 bill_quota_map* 表：%s（%s 原有 %d 行）" % (before, TABLE, old_n))
    print("改后 bill_quota_map* 表：%s" % after)
    print("新表：%d 行 ｜ 清单 %d 个 ｜ 来源文件 %d 本 ｜ 带清单名称 %d 行"
          % (n, nb, nn, filled))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
