# -*- coding: utf-8 -*-
"""追问：界面报缺的三项，是「费率文件本来不给」还是「该有却没读到」。
查 fee_row_2004（费用程序费项行）× fee_program_2004（专业），只读。
"""
import datetime
import sqlite3
import sys
from pathlib import Path

DB = Path(r"D:\dsh\计价软件\out\gld_derived.sqlite")
TARGETS = ["其他组织措施项目费", "工程排污费", "其他规费"]


def main() -> int:
    print(f"RUN_AT={datetime.datetime.now():%Y-%m-%d %H:%M:%S}")
    con = sqlite3.connect(f"file:{DB.as_posix()}?mode=ro", uri=True)
    cur = con.cursor()

    print("=== fee_rate_2004 全部 specialty ===")
    for r in cur.execute("select specialty, count(*) from fee_rate_2004 "
                         "group by specialty order by 1"):
        print(f"   {r[0]}\t{r[1]}")

    print("\n=== fee_rate_2004 里含「组织措施」/「排污」/「规费/养老/失业/医疗/公积金」的比率名 ===")
    for kw in ("组织措施", "排污", "规费", "养老", "失业", "医疗", "公积金"):
        rows = list(cur.execute(
            "select distinct ratio_name from fee_rate_2004 where ratio_name like ?",
            (f"%{kw}%",)))
        print(f"   [{kw}] " + " | ".join(r[0] for r in rows))

    print("\n=== fee_row_2004 里三项命中（join 专业）===")
    for t in TARGETS:
        rows = list(cur.execute("""
            select p.specialty, p.qingdan, count(distinct r.program_id) as n_prog
            from fee_row_2004 r join fee_program_2004 p on p.id = r.program_id
            where r.description like ?
            group by p.specialty, p.qingdan order by 1""", (f"%{t}%",)))
        print(f"-- {t} --")
        if not rows:
            print("   费用程序里 0 命中（没有任何程序的费项行叫这个名字）")
        for s, q, n in rows:
            print(f"   {s}\t{q}\t程序数={n}")

    print("\n=== 市政建筑 / 市政安装 / 园林 的一个真实程序，逐行费项 ===")
    for like in ("%市政建筑工程%", "%市政安装工程%", "%园林%"):
        row = cur.execute("""
            select id, specialty, src_file from fee_program_2004
            where specialty like ? and qingdan like '%13清单%'
            order by id limit 1""", (like,)).fetchone()
        print(f"\n-- {like} --> {row} --")
        if not row:
            continue
        for r in cur.execute("""
            select seq_no, cost_code, description, base_expr, rate
            from fee_row_2004 where program_id=? order by seq""", (row[0],)):
            print(f"   {r[0]:<6} {r[1]:<6} {r[2]}")

    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
