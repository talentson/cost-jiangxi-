# -*- coding: utf-8 -*-
r"""查 A1-29 的单位、单位系数、基价、人材机，判断「应有量 5.2169 vs 我们 1.04338」差 5 倍的成因。
只读 out\sjms_quota.sqlite。
"""
import datetime
import sqlite3
import sys
from pathlib import Path

DB = Path(r"D:\dsh\计价软件\out\sjms_quota.sqlite")


def main() -> int:
    print(f"RUN_AT={datetime.datetime.now():%Y-%m-%d %H:%M:%S}")
    con = sqlite3.connect(f"file:{DB.as_posix()}?mode=ro", uri=True)
    cur = con.cursor()

    print("=== quota 里 A1-29（全部库）===")
    for r in cur.execute("""
            select 库, 编号, 名称, 单位, 单位系数, 基价, 人工费, 材料费, 机械费
            from quota where 编号='A1-29'"""):
        print(f"   库={r[0]} 编号={r[1]} 名称={r[2]}")
        print(f"   单位={r[3]!r} 单位系数={r[4]!r} 基价={r[5]} 人工={r[6]} 材料={r[7]} 机械={r[8]}")

    print("\n=== A1 章里单位系数分布（前 12 种）===")
    for r in cur.execute("""
            select 单位, 单位系数, count(*) from quota
            where 库='tj2005' and 编号 like 'A1-%'
            group by 单位, 单位系数 order by 3 desc limit 12"""):
        print(f"   单位={r[0]!r}  系数={r[1]!r}  {r[2]} 条")

    print("\n=== A1-29 的消耗量（若有）===")
    cols = [x[1] for x in cur.execute("PRAGMA table_info(consumption)")]
    print(f"   consumption cols={cols}")
    code_col = "定额编号" if "定额编号" in cols else ("编号" if "编号" in cols else cols[1])
    for r in cur.execute(f"select * from consumption where {code_col}='A1-29' limit 12"):
        print(f"   {r}")

    print("\n=== 验证：5.2169 与 1.04338 的关系 ===")
    a, b = 5.2169, 1.04338
    print(f"   {a} / {b} = {a / b:.4f}")
    print(f"   {a} × 0.2 = {a * 0.2:.4f}   ← 若按 ÷5 记")
    print(f"   {b} × 5 = {b * 5:.4f}")
    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
