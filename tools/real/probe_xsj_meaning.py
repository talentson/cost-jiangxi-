# -*- coding: utf-8 -*-
r"""查 CLJXSJ / ZCJXSJ / SBJXSJ / JXJXSJ 这四个变量在费用文件里的
中文口径（base_remark），确认它们是「金额」还是「税额」。
只读 out\gld_derived.sqlite。
"""
import datetime
import sqlite3
import sys
from pathlib import Path

DB = Path(r"D:\dsh\计价软件\out\gld_derived.sqlite")
VARS = ["CLJXSJ", "ZCJXSJ", "SBJXSJ", "JXJXSJ"]


def main() -> int:
    print(f"RUN_AT={datetime.datetime.now():%Y-%m-%d %H:%M:%S}")
    con = sqlite3.connect(f"file:{DB.as_posix()}?mode=ro", uri=True)
    cur = con.cursor()

    print("=== fee_row_2004 里凡是 base 或 remark 提到这四个变量的行 ===")
    for v in VARS:
        rows = list(cur.execute("""
            select p.specialty, r.cost_code, r.description, r.base_expr, r.base_remark, r.rate
            from fee_row_2004 r join fee_program_2004 p on p.id = r.program_id
            where r.base_expr like ? or r.base_remark like ?
            limit 6""", (f"%{v}%", f"%{v}%")))
        print(f"\n-- {v} --")
        if not rows:
            print("   无行提及")
        for s, c, d, b, rm, rt in rows:
            print(f"   {s[:14]:<15} {c:<5} {d:<16} rate={rt!r:<6}")
            print(f"       base={b!r}")
            print(f"       remark={rm!r}")

    print("\n=== 费率字典里含「进项」「税额」「XSJ」的条目 ===")
    for r in cur.execute("""
            select tax_method, table_name, table_cn, key, value
            from fee_rate_dict_2004
            where value like '%进项%' or value like '%税额%' or key like '%XSJ%'
            limit 30"""):
        print(f"   {r[0]} | {r[1]} | {r[2]} | {r[3]} = {r[4]}")

    print("\n=== fee_rate_2004 里 ratio_key 含 XSJ 的行（若有）===")
    rows = list(cur.execute(
        "select ratio_key, ratio_name, count(*) from fee_rate_2004 "
        "where ratio_key like '%XSJ%' or ratio_name like '%进项%' group by 1,2"))
    print("   " + (" | ".join(f"{k}:{n}({c})" for k, n, c in rows) if rows else "无"))
    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
