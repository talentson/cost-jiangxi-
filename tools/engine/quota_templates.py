# -*- coding: utf-8 -*-
"""从工程库积累「清单 → 定额组合」模板：同类清单可复用历史组价方案。

只统计出现 ≥2 次的组合；每组记下定额编号序列与出现次数。
"""
from __future__ import annotations

import collections
import glob
import importlib.util
import json
import os
import re
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(HERE)), "out"))
DB = os.path.join(ROOT, "sjms_quota.sqlite")

spec = importlib.util.spec_from_file_location("bcm", os.path.join(HERE, "bill_code_map.py"))
bcm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bcm)


def _norm(name: str) -> str:
    t = re.sub(r"[（(][^）)]{0,20}[)）]", "", str(name or ""))
    return re.sub(r"[\s　]+", "", t)


def build(min_count: int = 2) -> int:
    combo = collections.defaultdict(list)
    for path in sorted(glob.glob(os.path.join(ROOT, "projects", "v1", "*", "project.json"))):
        d = json.load(open(path, encoding="utf-8"))
        for u in d.get("project", {}).get("units", []):
            for sec in u.get("sections", []):
                for b in sec.get("bills", []):
                    codes = [str(q.get("no") or "") for q in (b.get("quotas") or [])]
                    codes = [c for c in codes if c]
                    if codes:
                        combo[_norm(b.get("name"))].append(codes)
    con = sqlite3.connect(DB)
    con.execute("DROP TABLE IF EXISTS quota_template")
    con.execute("""CREATE TABLE quota_template(
        清单名称 TEXT PRIMARY KEY, 定额组合 TEXT, 出现次数 INT, 专业 TEXT, 建议前缀 TEXT)""")
    rows = []
    for name, seqs in combo.items():
        c = collections.Counter(tuple(s) for s in seqs)
        top, cnt = c.most_common(1)[0]
        if cnt < min_count:
            continue
        pre = bcm.recommend_prefix("01" + "") or ""
        rows.append((name, ",".join(top), cnt,
                     bcm.parse("01" + "").get("专业", ""), pre))
    con.executemany("INSERT OR REPLACE INTO quota_template VALUES (?,?,?,?,?)", rows)
    con.commit()
    n = con.execute("SELECT COUNT(*) FROM quota_template").fetchone()[0]
    con.close()
    print("清单定额模板 %d 条（组合出现 ≥%d 次）" % (n, min_count))
    return n


def lookup(bill_name: str, db: str = DB) -> list[dict]:
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        rows = con.execute("SELECT 定额组合, 出现次数 FROM quota_template WHERE 清单名称=?",
                           (_norm(bill_name),)).fetchall()
    except sqlite3.OperationalError:
        rows = []
    finally:
        con.close()
    return [{"定额组合": r[0].split(","), "出现次数": r[1]} for r in rows]


def main() -> int:
    n = build()
    for name in ("预埋铁件", "钢梯"):
        print("  %s → %s" % (name, lookup(name)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
