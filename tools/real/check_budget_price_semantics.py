# -*- coding: utf-8 -*-
"""核实 `resource_version.budget_price` 语义 + A10 价差率（金额加权，v1/v2 分开）。

结论用途（2026-11-11，A10 前置，写入 05）：
  budget_price = 定额预算价（2017 定额基价/编制期预算价），不是本工程送审/审定预算报价。
依据：① 源列【人材机2】表头「预算价」（import_real_project.py:213 取 r[5]）；
      ② v1/v2 逐行 budget_price 不一致 0（版本无关固定参考）；
      ③ 同码市场价才是当期价（综合工日 85 预算 / 91 市场；钢筋 3.07 / 3.74）。
所以 A10 `Σ量×市价/Σ量×预算价−1` = 市场价相对定额基期的累计价差率，
只能做价差披露/待核实，不能做材料价合理性阈值；且必须先钉版本（v2 审定 / v1 送审）。

复现：python tools\\real\\check_budget_price_semantics.py  # exit 0 = 全部核对完成
"""
import glob
import os
import sqlite3
import sys

WS = r"D:\dsh\计价软件"
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def main():
    dirs = sorted(glob.glob(os.path.join(WS, "out", "projects", "real", "白改黑-*")))
    print("%-14s %10s %10s %10s %8s" % (
        "路", "v1偏离%", "v2偏离%", "跨版本不一致", "行数"))
    total_bad = 0
    for src in dirs:
        name = os.path.basename(src).replace("白改黑-", "")
        db = os.path.join(src, "project.db")
        if name == "项目级" or not os.path.exists(db):
            continue
        con = sqlite3.connect("file:%s?mode=ro" % db.replace("\\", "/"), uri=True)
        con.row_factory = sqlite3.Row
        tabs = [r[0] for r in con.execute("select name from sqlite_master where type='table'")]
        if "resource_version" not in tabs:
            print("%-14s 无 resource_version" % name)
            con.close()
            continue
        b1 = {(r["code"], r["kind"]): r["budget_price"] for r in con.execute(
            "select code,kind,budget_price from resource_version where ver='v1'")}
        bad = 0
        for r in con.execute("select code,kind,budget_price from resource_version where ver='v2'"):
            k = (r["code"], r["kind"])
            if k in b1 and abs((b1[k] or 0) - (r["budget_price"] or 0)) > 1e-9:
                bad += 1
        rates = []
        for ver in ("v1", "v2"):
            row = con.execute(
                "select sum(qty*budget_price), sum(qty*market_price) from resource_version"
                " where ver=? and qty is not null and budget_price is not null"
                " and market_price is not null and budget_price>0", (ver,)).fetchone()
            b, m = row[0], row[1]
            rates.append((m / b - 1) * 100 if b else None)
        n = con.execute("select count(*) from resource_version where ver='v1'").fetchone()[0]
        con.close()
        total_bad += bad
        print("%-14s %10s %10s %10d %8d" % (
            name, "%.2f" % rates[0] if rates[0] is not None else "-",
            "%.2f" % rates[1] if rates[1] is not None else "-", bad, n))
    print("\n跨版本 budget_price 不一致合计 = %d（应 0：版本无关⇒定额预算价）" % total_bad)
    print("RESULT=%s" % ("PASS" if total_bad == 0 else "FAIL"))
    return 0 if total_bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
