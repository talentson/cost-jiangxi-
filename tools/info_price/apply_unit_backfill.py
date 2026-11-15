# -*- coding: utf-8 -*-
"""把 unit_backfill.csv 里「已回填」的行写库：unit_status='VERIFIED_BACKFILL'、level=1、
unit_src/verified_by/verified_at/unit_crop 一并落。未识别行保持 UNVERIFIED。
用法：python apply_unit_backfill.py 2021-06
"""
import csv, os, sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
WS = r"D:\dsh\计价软件"
DB = os.path.join(WS, "out", "信息价", "info_price.sqlite")
GATE = os.path.join(WS, "out", "信息价", "_gate")


def main():
    issue = sys.argv[1] if len(sys.argv) > 1 else "2021-06"
    p = os.path.join(GATE, issue, "unit_backfill.csv")
    if not os.path.exists(p):
        print("NO_FILE", p); return 3
    con = sqlite3.connect(DB)
    cur = con.cursor()
    cols = {r[1] for r in cur.execute("pragma table_info(info_price)")}
    for c in ("unit_src", "verified_by", "verified_at", "unit_crop"):
        if c not in cols:
            cur.execute("alter table info_price add column %s text" % c)
    n = 0
    for r in csv.DictReader(open(p, encoding="utf-8-sig")):
        if r["判定"] != "已回填":
            continue
        cur.execute("""update info_price set unit=?, unit_status='VERIFIED_BACKFILL', level=1,
                       unit_src=?, verified_by=?, verified_at=?, unit_crop=?
                       where issue=? and page=? and name=? and ifnull(spec,'')=? and ifnull(unit,'')=''""",
                    (r["回填单位"], r["unit_src"], r["verified_by"], r["verified_at"], r["裁图"],
                     issue, int(r["页码"]), r["材料名称"], r["规格"]))
        n += cur.rowcount
    con.commit()
    print("%s 回填写库 %d 行" % (issue, n))
    for st, c in cur.execute("""select unit_status, count(*) from info_price where issue=?
                                group by 1 order by 2 desc""", (issue,)):
        print("  %-20s %d" % (st, c))
    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
