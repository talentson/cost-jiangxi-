# -*- coding: utf-8 -*-
r"""查 2004 体系「增值税(进项税额)」行在费用程序里的 rate/base，
以及费率表里是否有进项税率键。判断 J=0 是「缺陷」还是「本就没这笔」。
只读 out\gld_derived.sqlite。
"""
import datetime
import sqlite3
import sys
from pathlib import Path

DB = Path(r"D:\dsh\计价软件\out\gld_derived.sqlite")


def main() -> int:
    print(f"RUN_AT={datetime.datetime.now():%Y-%m-%d %H:%M:%S}")
    con = sqlite3.connect(f"file:{DB.as_posix()}?mode=ro", uri=True)
    cur = con.cursor()

    print("=== 建筑专业（一般计税·13清单04定额）费用程序里含「增值税」/「进项」的行 ===")
    row = cur.execute("""
        select id, specialty, src_file from fee_program_2004
        where specialty='建筑装饰工程/建筑工程' and qingdan='13清单04定额'
              and tax_method='一般计税' order by id limit 1""").fetchone()
    print(f"program={row}")
    if row:
        for r in cur.execute("""
                select seq_no, cost_code, description, base_expr, base_remark, rate
                from fee_row_2004 where program_id=? order by seq""", (row[0],)):
            print(f"   {r[0]:<6} {r[1]:<6} {r[2]:<24} rate={r[5]!r:<8} base={r[3]!r}")

    print("\n=== 所有程序里含「进项」的行名与 rate（去重）===")
    for r in cur.execute("""
            select description, rate, count(*) from fee_row_2004
            where description like '%进项%' group by description, rate order by 3 desc"""):
        print(f"   {r[0]:<28} rate={r[1]!r:<8} 出现 {r[2]} 次")

    print("\n=== 费率表里含「进项」/「销项」的 ratio_name ===")
    for r in cur.execute("""
            select ratio_name, count(*), min(rate), max(rate) from fee_rate_2004
            where ratio_name like '%进项%' or ratio_name like '%销项%' or ratio_name like '%税金%'
            group by ratio_name order by 2 desc"""):
        print(f"   {r[0]:<20} {r[1]} 行  rate {r[2]}~{r[3]}")

    print("\n=== 建筑程序 J 行及其分项逐条（确认 base 是金额还是比率）===")
    if row:
        rows = list(cur.execute("""
            select seq_no, cost_code, description, base_expr, rate from fee_row_2004
            where program_id=? and (cost_code like 'J%' or cost_code='K' or cost_code='M')
            order by seq""", (row[0],)))
        for r in rows:
            print(f"   {r[0]:<6} {r[1]:<6} {r[2]:<24} rate={r[4]!r:<8} base={r[3]!r}")

    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
