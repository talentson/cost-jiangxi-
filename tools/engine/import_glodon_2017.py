# -*- coding: utf-8 -*-
"""把广联达江西 2017 定额库索引导入：编号 + 真实名称（破解所得）。"""
from __future__ import annotations

import glob
import importlib.util
import os
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))  # repo root
spec = importlib.util.spec_from_file_location("gi", os.path.join(HERE, "parse_glodon_index.py"))
gi = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gi)
from tools.engine.quota_2017_source import recompute  # noqa: E402

ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out"))
DB = os.path.join(ROOT, "sjms_quota.sqlite")


def main() -> int:
    con = sqlite3.connect(DB)
    con.execute("""CREATE TABLE IF NOT EXISTS quota_2017_glodon(
        库 TEXT, 编号 TEXT, 名称 TEXT, 来源 TEXT)""")
    con.execute("DELETE FROM quota_2017_glodon")
    total, per = 0, []
    for idx in glob.glob(os.path.join(gi.GSP_ROOT, "*", "数据", "子目索引.Index")):
        lib = idx.split(os.sep)[-3]
        rows = gi.parse_index(idx)
        con.executemany("INSERT INTO quota_2017_glodon VALUES (?,?,?,?)",
                        [(lib, r["编号"], r["名称"], "广联达2017索引") for r in rows])
        total += len(rows)
        per.append((lib, len(rows)))
    con.commit()
    # 用破解出的名称覆盖 quota_2017_full 的错误名称
    # 按「书 ↔ 库」精确匹配（不同专业/册次编号会重复，不能只按编号）
    MAP = [("房建", "房屋建筑"), ("市政", "市政工程消耗量"), ("安装", "通用安装")]
    for book_prefix, lib_kw in MAP:
        con.execute("""
            UPDATE quota_2017_full
            SET 名称 = (SELECT g.名称 FROM quota_2017_glodon g
                        WHERE g.编号 = quota_2017_full.编号 AND g.库 LIKE ?
                          AND length(trim(g.名称)) > 3 LIMIT 1)
            WHERE 书 LIKE ? AND EXISTS (
                SELECT 1 FROM quota_2017_glodon g
                WHERE g.编号 = quota_2017_full.编号 AND g.库 LIKE ?
                  AND length(trim(g.名称)) > 3)
        """, ("%" + lib_kw + "%(2017)%", book_prefix + "%", "%" + lib_kw + "%(2017)%"))
    con.commit()
    # 名称被覆盖后必须同步刷新「来源」，否则重建链会把广联达名称标成 OCR。
    res = recompute(con)
    con.close()
    print("导入 %d 条（%d 册）｜名称来源刷新 matched=%d changed=%d"
          % (total, len(per), res["matched"], res["changed"]))
    for lib, n in per:
        print("  %-40s %5d" % (lib[:38], n))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
