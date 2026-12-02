# -*- coding: utf-8 -*-
"""全库税率口径审计：信息价税率标注完整性、定额材料价口径、价差可算比例。

只读分析，不改任何库。
"""
from __future__ import annotations

import collections
import os
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(HERE)), "out"))
QDB = os.path.join(ROOT, "sjms_quota.sqlite")
IPDB = os.path.join(ROOT, "信息价", "info_price.sqlite")


def audit_info_price() -> dict:
    """信息价税率标注情况。"""
    if not os.path.isfile(IPDB):
        return {"状态": "缺库"}
    con = sqlite3.connect(f"file:{IPDB}?mode=ro", uri=True)
    try:
        total = con.execute("SELECT COUNT(*) FROM info_price WHERE ifnull(usable,0)=1").fetchone()[0]
        rows = con.execute(
            "SELECT ifnull(tax,'') FROM info_price WHERE ifnull(usable,0)=1").fetchall()
    finally:
        con.close()
    cnt = collections.Counter()
    for (t,) in rows:
        s = str(t).strip()
        if not s or s in ("/", "-", "—"):
            cnt["未标注"] += 1
        elif "%" in s:
            cnt["带%号"] += 1
        elif s.replace(".", "", 1).isdigit():
            cnt["纯数字"] += 1
        else:
            cnt["其他"] += 1
    # 可解析：带 % 号的（如「13%」）与纯数字（如「13」）都算，只要含数字
    import re as _re
    parsable = sum(1 for (t,) in rows if _re.search(r"\d", str(t or "")))
    return {"可用行": total, "分类": dict(cnt), "可解析行": parsable,
            "覆盖率%": round(100.0 * parsable / max(total, 1), 2),
            "不可解析行": total - parsable}


def audit_quota_material() -> dict:
    """定额材料：凡能匹配到信息价的，价差是否可算。"""
    con = sqlite3.connect(f"file:{QDB}?mode=ro", uri=True)
    try:
        rows = con.execute(
            "SELECT COUNT(DISTINCT 子目编号) FROM quota_consum_full "
            "WHERE 册 LIKE '%2017%' AND 类别='2'").fetchone()[0]
        mats = con.execute(
            "SELECT COUNT(DISTINCT 人材机名称 || '|' || ifnull(人材机单位,'')) "
            "FROM quota_consum_full WHERE 册 LIKE '%2017%' AND 类别='2'").fetchone()[0]
        pure_labor = con.execute(
            "SELECT COUNT(*) FROM (SELECT 子目编号 FROM quota_consum_full "
            "WHERE 册 LIKE '%2017%' GROUP BY 子目编号 "
            "HAVING SUM(CASE WHEN 类别='2' THEN 1 ELSE 0 END)=0)").fetchone()[0]
    finally:
        con.close()
    return {"2017含材料子目": rows, "材料种类(名称+单位)": mats,
            "纯人工子目(不参与价差)": pure_labor}


def audit_diff_coverage(sample: int = 400) -> dict:
    """抽样：多少材料能在信息价匹配到（决定价差可算比例）。"""
    import importlib.util
    sp = importlib.util.spec_from_file_location("pdt", os.path.join(HERE, "price_diff_table.py"))
    pdt = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(pdt)
    con = sqlite3.connect(f"file:{QDB}?mode=ro", uri=True)
    try:
        codes = [r[0] for r in con.execute(
            "SELECT DISTINCT 子目编号 FROM quota_consum_full WHERE 册 LIKE '%2017%' "
            "AND 类别='2' LIMIT ?", (sample,))]
    finally:
        con.close()
    r = pdt.build_diff(codes)
    total = len(r["明细"])
    ok = r["可调整行"]
    return {"抽样子目": len(codes), "价差明细行": total, "可调整行": ok,
            "待询价行": r["待询价行"], "单位不符行": r["单位不符行"],
            "可算比例%": round(100.0 * ok / max(total, 1), 2)}


def main() -> int:
    print("=== 一、信息价税率标注 ===")
    a = audit_info_price()
    if a.get("状态") != "缺库":
        print("   可用行 %s｜税率可解析 %s（%.2f%%）｜不可解析 %s"
              % (format(a["可用行"], ","), format(a["可解析行"], ","), a["覆盖率%"],
                 format(a["不可解析行"], ",")))
        for k, v in a["分类"].items():
            print("      %-8s %s" % (k, format(v, ",")))
    print("=== 二、2017 定额材料面 ===")
    b = audit_quota_material()
    for k, v in b.items():
        print("   %-24s %s" % (k, format(v, ",")))
    print("=== 三、价差可算比例（抽样 400 子目）===")
    c = audit_diff_coverage()
    for k, v in c.items():
        print("   %-14s %s" % (k, v))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
