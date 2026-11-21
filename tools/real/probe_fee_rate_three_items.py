# -*- coding: utf-8 -*-
"""查 2004 费率/费项层：市政建筑/市政安装/园林绿化 是否本来就没有
「其他组织措施项目费」「工程排污费」「其他规费」这三项。
只读，不改任何库。
"""
import datetime
import sqlite3
import sys
from pathlib import Path

DB = Path(r"D:\dsh\计价软件\out\gld_derived.sqlite")
TARGETS = ["其他组织措施项目费", "工程排污费", "其他规费"]
PROFS = ["市政建筑工程", "市政安装工程", "园林绿化工程",
         "建筑工程", "装饰工程", "安装工程"]


def cols_of(cur, table):
    return [r[1] for r in cur.execute(f"PRAGMA table_info({table})")]


def dump_sample(cur, table, n=3):
    cols = cols_of(cur, table)
    print(f"\n### {table} cols={cols}")
    total = cur.execute(f"select count(*) from {table}").fetchone()[0]
    print(f"    rows={total}")
    for r in cur.execute(f"select * from {table} limit {n}"):
        print(f"    {r}")


def main() -> int:
    print(f"RUN_AT={datetime.datetime.now():%Y-%m-%d %H:%M:%S}")
    print(f"DB={DB}")
    if not DB.exists():
        return 2
    con = sqlite3.connect(f"file:{DB.as_posix()}?mode=ro", uri=True)
    cur = con.cursor()

    for t in ("fee_program_2004", "fee_row_2004", "fee_rate_dict_2004"):
        dump_sample(cur, t)

    # ---- fee_row_2004：费项行 ----
    if "fee_row_2004" in [r[0] for r in cur.execute(
            "select name from sqlite_master where type='table'")]:
        cols = cols_of(cur, "fee_row_2004")
        prof_col = next((c for c in cols if c in ("specialty", "profession", "prof")), None)
        name_col = next((c for c in cols if c in ("name", "fee_name", "row_name", "ratio_name")), None)
        print(f"\n=== fee_row_2004 prof_col={prof_col} name_col={name_col} ===")
        if prof_col and name_col:
            print("\n-- 各专业行数 --")
            for r in cur.execute(f"select {prof_col}, count(*) from fee_row_2004 "
                                 f"group by {prof_col} order by 2 desc"):
                print(f"   {r[0]}\t{r[1]}")
            print("\n-- 三项在各专业的出现次数 --")
            for t in TARGETS:
                rows = list(cur.execute(
                    f"select {prof_col}, count(*) from fee_row_2004 "
                    f"where {name_col} like ? group by {prof_col}", (f"%{t}%",)))
                print(f"   {t}: " + (", ".join(f"{p}={n}" for p, n in rows) or "全部专业 0 命中"))
            print("\n-- 六专业行名（★=三项之一）--")
            for p in PROFS:
                names = [r[0] for r in cur.execute(
                    f"select distinct {name_col} from fee_row_2004 where {prof_col}=? "
                    f"order by {name_col}", (p,))]
                print(f"   -- {p} 共 {len(names)} 项 --")
                for n in names:
                    mark = " ★" if any(t in (n or "") for t in TARGETS) else ""
                    print(f"      {n}{mark}")

    # ---- fee_rate_2004：费率 ----
    cols = cols_of(cur, "fee_rate_2004")
    print("\n=== fee_rate_2004（specialty / ratio_name）===")
    print("-- 三项在比率名里 --")
    for t in TARGETS:
        rows = list(cur.execute(
            "select specialty, count(*) from fee_rate_2004 "
            "where ratio_name like ? group by specialty", (f"%{t}%",)))
        print(f"   {t}: " + (", ".join(f"{p}={n}" for p, n in rows) or "0 命中"))
    print("\n-- 六专业专有比率名 --")
    for p in PROFS:
        names = [r[0] for r in cur.execute(
            "select distinct ratio_name from fee_rate_2004 where specialty=? "
            "order by ratio_name", (p,))]
        print(f"   -- {p} 共 {len(names)} 项 -- " + " | ".join(str(x) for x in names))

    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
