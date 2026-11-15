# -*- coding: utf-8 -*-
"""从 info_price.sqlite 回灌某一期的 CSV（含 单位状态 列），用于修复被覆盖的产物。
用法：python export_issue_csv.py 2021-06 [--db ..] [--out ..]
"""
import argparse, csv, os, sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
WS = r"D:\dsh\计价软件"
DB = os.path.join(WS, "out", "信息价", "info_price.sqlite")
FIELDS = ["期号", "年", "月", "页码", "序号", "材料名称", "规格型号", "单位", "城市",
          "价格", "税率", "分节", "备注", "来源PDF", "单位状态"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("issue")
    ap.add_argument("--db", default=DB)
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    out = a.out or os.path.join(WS, "out", "信息价", "csv_2021", a.issue + ".v10.csv")
    con = sqlite3.connect("file:" + a.db + "?mode=ro", uri=True)
    rows = con.execute("""select issue,year,month,page,seq,name,spec,unit,city,price,tax,src_pdf,unit_status
                          from info_price where issue=? order by page, cast(seq as integer), city""",
                       (a.issue,)).fetchall()
    con.close()
    os.makedirs(os.path.dirname(out), exist_ok=True)
    if os.path.exists(out):
        import shutil, time as _t
        shutil.copy2(out, out + ".bak." + _t.strftime("%Y%m%d_%H%M%S"))
    with open(out, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        for r in rows:
            w.writerow({"期号": r[0], "年": r[1], "月": r[2], "页码": r[3], "序号": r[4],
                        "材料名称": r[5], "规格型号": r[6], "单位": r[7], "城市": r[8],
                        "价格": r[9], "税率": r[10], "分节": "", "备注": "db回灌",
                        "来源PDF": r[11], "单位状态": r[12]})
    ver = sum(1 for r in rows if r[12] == "VERIFIED")
    print("回灌 %s：行 %d（VERIFIED %d / UNVERIFIED %d）-> %s" % (a.issue, len(rows), ver, len(rows) - ver, out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
