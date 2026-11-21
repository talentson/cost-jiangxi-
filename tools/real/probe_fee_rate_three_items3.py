# -*- coding: utf-8 -*-
"""第三问：三项的费率到底在不在盘上。
1) fee_rate_2004 里这几个 ratio_name 归哪些 specialty
2) 三个程序对应费项行的 rate 字段是否有值
3) 建筑专业同位置行做对照
只读。
"""
import datetime
import sqlite3
import sys
from pathlib import Path

DB = Path(r"D:\dsh\计价软件\out\gld_derived.sqlite")
NAMES = ["其他组织措施费", "其他组织措施项目费", "工程排污费", "规费",
         "工程排污费、其他规费", "七项组织措施费"]


def main() -> int:
    print(f"RUN_AT={datetime.datetime.now():%Y-%m-%d %H:%M:%S}")
    con = sqlite3.connect(f"file:{DB.as_posix()}?mode=ro", uri=True)
    cur = con.cursor()

    print("=== ① fee_rate_2004 中这些 ratio_name 的归属 ===")
    for n in NAMES:
        rows = list(cur.execute(
            "select specialty, count(*), min(rate), max(rate) from fee_rate_2004 "
            "where ratio_name=? group by specialty order by 1", (n,)))
        print(f"-- {n} --")
        if not rows:
            print("   费率表里没有这个名字")
        for s, c, lo, hi in rows:
            print(f"   {s}\trate {lo}~{hi}\t{c} 行")

    print("\n=== ② 市政建筑/市政安装/园林/建筑 四程序：D3 与 I2 两行的 rate ===")
    for like in ("市政工程/市政建筑工程", "市政工程/市政安装工程",
                 "园林工程/园林工程", "建筑装饰工程/建筑工程"):
        row = cur.execute("""
            select id, specialty, src_file from fee_program_2004
            where specialty=? and qingdan='13清单04定额' and tax_method='一般计税'
            order by id limit 1""", (like,)).fetchone()
        if not row:
            print(f"\n-- {like}: 无程序 --")
            continue
        print(f"\n-- {like}  program_id={row[0]}  {Path(row[2]).name} --")
        for seq_no, code, desc, base, rate in cur.execute("""
                select seq_no, cost_code, description, base_expr, rate
                from fee_row_2004 where program_id=? order by seq""", (row[0],)):
            if code in ("D2", "D3", "I1", "I2", "I11", "D1"):
                print(f"   {seq_no:<6} {code:<5} {desc:<28} rate={rate!r}  base={base!r}")

    print("\n=== ③ 三个专业在费率表里的全部 ratio_name（去重）===")
    for s in ("市政建筑工程", "市政安装工程", "园林工程", "建筑工程"):
        names = [r[0] for r in cur.execute(
            "select distinct ratio_name from fee_rate_2004 where specialty=? order by 1", (s,))]
        print(f"-- {s}  {len(names)} 项 --")
        print("   " + " | ".join(str(x) for x in names))

    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
