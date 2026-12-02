# -*- coding: utf-8 -*-
"""定额材料名 vs 信息价材料名：差异归类，找出「可映射但没映射」的部分。

分类：
  A 完全同名        —— 已能匹配
  B 去规格后同名    —— _core() 已覆盖
  C 主词包含        —— 一方是另一方子串（可加规则）
  D 疑似同义（人工别名词典）
  E 真正缺失        —— 信息价无同类材料
"""
from __future__ import annotations

import collections
import importlib.util
import os
import re
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, r"D:/dsh/计价软件/_pylibs2")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(HERE)), "out"))
QDB = os.path.join(ROOT, "sjms_quota.sqlite")


def _core(name: str) -> str:
    t = re.sub(r"[（(][^）)]{0,24}[)）]", "", str(name or ""))
    t = re.sub(r"[A-Za-zα-ωΑ-Ω]*\d+[\d.\-~～]*(?:mm|cm|m|kg|t|kW|#)?", "", t)
    t = re.sub(r"[\s　].*$", "", t)
    return t.strip() or str(name or "")


def quota_names(limit: int = 0) -> collections.Counter:
    con = sqlite3.connect(f"file:{QDB}?mode=ro", uri=True)
    try:
        sql = ("SELECT 人材机名称, COUNT(DISTINCT 子目编号) FROM quota_consum_full "
               "WHERE 册 LIKE '%2017%' AND 类别='2' GROUP BY 人材机名称")
        rows = con.execute(sql).fetchall()
    finally:
        con.close()
    c = collections.Counter()
    for nm, n in rows:
        c[nm] = n
    if limit:
        return collections.Counter(dict(c.most_common(limit)))
    return c


def ip_names() -> set:
    sp = importlib.util.spec_from_file_location("ipc", os.path.join(HERE, "ip_cache.py"))
    ipc = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(ipc)
    return set(ipc.load().keys())


def classify() -> dict:
    qn = quota_names()
    ips = ip_names()
    ip_cores = {_core(n): n for n in ips}
    buckets = collections.defaultdict(list)
    for nm, cnt in qn.most_common():
        core = _core(nm)
        if nm in ips:
            buckets["A 完全同名"].append((nm, cnt, nm))
        elif core in ip_cores:
            buckets["B 去规格后同名"].append((nm, cnt, ip_cores[core]))
        else:
            hit = next((n for n in ips if core and (core in n or n in core)), None)
            if hit:
                buckets["C 主词包含"].append((nm, cnt, hit))
            else:
                buckets["E 真正缺失"].append((nm, cnt, ""))
    return {"总数": len(qn), "分类": {k: len(v) for k, v in buckets.items()},
            "明细": {k: v[:20] for k, v in buckets.items()}}


def main() -> int:
    r = classify()
    print("定额材料名 %d 种" % r["总数"])
    for k in sorted(r["分类"]):
        print("   %-16s %4d 种" % (k, r["分类"][k]))
    print("=== B 类样例（去规格后同名，说明 _core 有效）===")
    for nm, cnt, hit in r["明细"].get("B 去规格后同名", [])[:8]:
        print("   %-24s → %-20s 子目%3d" % (str(nm)[:22], str(hit)[:18], cnt))
    print("=== C 类样例（主词包含，可加规则）===")
    for nm, cnt, hit in r["明细"].get("C 主词包含", [])[:8]:
        print("   %-24s ≈ %-20s 子目%3d" % (str(nm)[:22], str(hit)[:18], cnt))
    print("=== E 类 Top（真正缺失）===")
    for nm, cnt, _ in r["明细"].get("E 真正缺失", [])[:10]:
        print("   %-24s 子目%3d" % (str(nm)[:22], cnt))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
