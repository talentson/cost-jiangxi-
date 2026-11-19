# -*- coding: utf-8 -*-
"""扫描目录下所有 GBQ 导出 xls，抽出表-09 并入库（去重）。

用法：python tools/engine/ingest_table09_dir.py <目录>
"""
import os
import sqlite3
import sys
import tempfile

sys.path.insert(0, r"D:/dsh/计价软件")
sys.path.insert(0, r"D:/dsh/计价软件/_pylibs2")
sys.stdout.reconfigure(encoding="utf-8")
import xlrd
from tools.engine import extract_nas_pairs as E
from tools.import_ import gbq4_table09 as T

DB = r"D:/dsh/计价软件/out/sjms_quota.sqlite"


def main(root: str) -> int:
    con = sqlite3.connect(DB)
    cur = con.cursor()
    have = {(r[0], r[1], r[2]) for r in cur.execute(
        "SELECT 清单编码, 定额编号, 含量 FROM bill_quota_ref_all")}
    books = with09 = added = 0
    for dirpath, _d, files in os.walk(root):
        for f in files:
            if not f.lower().endswith((".xls", ".xlsx")):
                continue
            p = os.path.join(dirpath, f)
            books += 1
            try:
                titles = xlrd.open_workbook(p).sheet_names()
            except Exception:
                continue
            if not any("综合单价分析" in t for t in titles):
                continue
            try:
                target = T.find_table09_title(titles)
            except Exception:
                continue
            with09 += 1
            tmp = os.path.join(tempfile.gettempdir(), "t09_%d.xlsx" % (abs(hash(p)) % 100000))
            try:
                T.export_table09(p, tmp)
                pairs = E.pairs_from_book(tmp)
            except Exception as exc:
                print("跳过", f, exc.__class__.__name__)
                continue
            for code, quota, name, qty in pairs:
                key = (code, quota, float(qty))
                if key in have:
                    continue
                have.add(key)
                cur.execute("INSERT INTO bill_quota_ref_all VALUES (?,?,?,?,?,?,?,?,?)",
                            (code, "", quota, name, float(qty), "GBQ导出:" + os.path.basename(dirpath),
                             "", 1.0, float(qty)))
                added += 1
    con.commit()
    total = cur.execute("SELECT COUNT(*) FROM bill_quota_ref_all").fetchone()[0]
    bills = cur.execute("SELECT COUNT(DISTINCT 清单编码) FROM bill_quota_ref_all").fetchone()[0]
    con.close()
    print(f"扫描 {books} 个工作簿，含表-09 {with09} 本，新增 {added} 对；"
          f"bill_quota_ref_all 合计 {total} 对 / {bills} 清单")
    return 0


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        raise SystemExit(2)
    raise SystemExit(main(sys.argv[1]))
