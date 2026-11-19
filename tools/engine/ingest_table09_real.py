# -*- coding: utf-8 -*-
"""把真实 GBQ 表-09 导出件解析成「清单→定额子目+含量」，并入 bill_quota_ref_all。

特征从 gbq_project_boq 同编码行补；无特征则留空（不臆造）。
"""
import os
import sqlite3
import sys

sys.path.insert(0, r"D:/dsh/计价软件")
sys.path.insert(0, r"D:/dsh/计价软件/_pylibs2")
sys.stdout.reconfigure(encoding="utf-8")
from tools.engine import extract_nas_pairs as E  # noqa: E402

DB = r"D:/dsh/计价软件/out/sjms_quota.sqlite"
SRC = r"D:/dsh/计价软件/samples/导出/表09_真实/表09_19号楼.xlsx"
LABEL = "GBQ导出:19#楼室外钢梯"


def main() -> int:
    pairs = E.pairs_from_book(SRC)
    con = sqlite3.connect(DB)
    cur = con.cursor()
    feats = {}
    for code, feat in cur.execute(
            "SELECT 清单编码, 项目特征 FROM gbq_project_boq WHERE trim(ifnull(项目特征,''))<>''"):
        feats.setdefault(str(code)[:9], feat)
    have = {(r[0], r[1], r[2]) for r in cur.execute(
        "SELECT 清单编码, 定额编号, 含量 FROM bill_quota_ref_all")}
    added = 0
    for code, quota, name, qty in pairs:
        key = (code, quota, float(qty))
        if key in have:
            continue
        feat = feats.get(str(code)[:9], "")
        cur.execute("INSERT INTO bill_quota_ref_all VALUES (?,?,?,?,?,?,?,?,?)",
                    (code, feat, quota, name, float(qty), LABEL, "", 1.0, float(qty)))
        added += 1
    con.commit()
    total = cur.execute("SELECT COUNT(*) FROM bill_quota_ref_all").fetchone()[0]
    bills = cur.execute("SELECT COUNT(DISTINCT 清单编码) FROM bill_quota_ref_all").fetchone()[0]
    con.close()
    print(f"真实表-09 解析 {len(pairs)} 对，新增 {added} 对；bill_quota_ref_all 合计 {total} 对 / {bills} 清单")
    for p in pairs[:6]:
        print("  ", p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
