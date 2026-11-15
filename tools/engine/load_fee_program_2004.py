# -*- coding: utf-8 -*-
"""装载 江西2004 序列取费程序 → 派生库 out\\gld_derived.sqlite（引擎自有库，gld.sqlite 只读）。

数据源：out\\取费程序_江西2004.csv（数据侧交付：181 个明文费用文件 / 3,342 条记录）。
口径：只装**明文**费用文件；加密 .DJ 由数据侧标「待核实」，本脚本不装载、不引用。

程序粒度：**一个明文费用文件 = 一个程序**（181 个），便于按「清单体系 × 计税 × 专业」精确选用；
例：19#楼（13清单 + 2004 定额）对账用 `清单计价__费用文件__…13清单04定额…` 的程序。

用法：
  D:\\工作\\audit\\.venv\\Scripts\\python.exe tools\\engine\\load_fee_program_2004.py
"""

import csv
import datetime
import os
import re
import sqlite3
import sys

WS = r"D:\dsh\计价软件"
CSV = os.path.join(WS, "out", "取费程序_江西2004.csv")
DB = os.path.join(WS, "out", "gld_derived.sqlite")
MD = os.path.join(WS, "out", "取费程序_江西2004_装载报告.md")

DDL = """
CREATE TABLE IF NOT EXISTS source_registry(
  id INTEGER PRIMARY KEY, src_name TEXT, src_file TEXT, rows INTEGER,
  loaded_at TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS fee_program_2004(
  id INTEGER PRIMARY KEY, program_key TEXT UNIQUE, pricing_method TEXT,
  category TEXT, qingdan TEXT, tax_method TEXT, specialty TEXT,
  src_file TEXT, n_rows INTEGER);
CREATE TABLE IF NOT EXISTS fee_row_2004(
  id INTEGER PRIMARY KEY, program_id INTEGER, seq INTEGER, seq_no TEXT,
  cost_code TEXT, description TEXT, base_expr TEXT, base_remark TEXT,
  rate NUMERIC, calc_remark TEXT, in_compete TEXT, is_output TEXT);
"""


def clean(v):
    v = (v or "").strip()
    if len(v) >= 2 and v[0] == "'" and v[-1] == "'":
        v = v[1:-1]
    return v.strip()


def classify(fname):
    """从 __file 解析 (pricing_method, category, qingdan, tax_method, specialty)。"""
    parts = fname.split("__")
    method = parts[0] if parts else "其他"
    category = parts[1] if len(parts) > 1 else ""
    tax = "简易计税" if "简易计税" in fname else (
        "一般计税" if "一般计税" in fname else "")
    m = re.search(r"(\d+清单(?:\d+定额)?|\d+定额)", fname)
    qingdan = m.group(1) if m else ""
    stem = os.path.splitext(parts[-1])[0] if parts else fname
    specialty = stem
    for p in parts[2:-1]:
        if p.endswith("工程") and "清单" not in p and "定额" not in p:
            specialty = "%s/%s" % (p, stem)
            break
    return method, category, qingdan, tax, specialty


def main():
    if not os.path.exists(CSV):
        print("MISSING %s" % CSV)
        return 1
    rows = list(csv.DictReader(open(CSV, encoding="utf-8-sig", newline="")))
    files = {r["__file"] for r in rows}
    print("CSV rows=%d files=%d" % (len(rows), len(files)))

    con = sqlite3.connect(DB)
    # 派生库可重建：先删旧表再建（schema 变更时避免列缺失）
    con.executescript("DROP TABLE IF EXISTS fee_row_2004;"
                      "DROP TABLE IF EXISTS fee_program_2004;")
    con.executescript(DDL)
    for t in ("fee_row_2004", "fee_program_2004"):
        con.execute("delete from %s" % t)
    con.execute("delete from source_registry where src_name='fee_program_2004'")

    pid_of = {}
    for f in sorted(files):
        method, category, qingdan, tax, specialty = classify(f)
        cur = con.execute(
            "insert into fee_program_2004(program_key,pricing_method,category,qingdan,"
            "tax_method,specialty,src_file,n_rows) values(?,?,?,?,?,?,?,0)",
            (f, method, category, qingdan, tax, specialty, f))
        pid_of[f] = cur.lastrowid

    seq_of = {}
    for r in rows:
        pid = pid_of[r["__file"]]
        k = pid
        seq_of[k] = seq_of.get(k, 0) + 1
        con.execute(
            "insert into fee_row_2004(program_id,seq,seq_no,cost_code,description,"
            "base_expr,base_remark,rate,calc_remark,in_compete,is_output)"
            " values(?,?,?,?,?,?,?,?,?,?,?)",
            (pid, seq_of[k], clean(r["SequenceNo"]), clean(r["CostCode"]),
             clean(r["Description"]), clean(r["BaseAmount"]),
             clean(r["BaseAmountRemark"]),
             float(clean(r["CostRatio"])) if clean(r["CostRatio"]) else None,
             clean(r["Remark"]), clean(r["InCompeteFlag"]), clean(r["Output"])))
    for f, pid in pid_of.items():
        n = con.execute("select count(*) from fee_row_2004 where program_id=?",
                        (pid,)).fetchone()[0]
        con.execute("update fee_program_2004 set n_rows=? where id=?", (n, pid))

    con.execute("insert into source_registry(src_name,src_file,rows,loaded_at,note)"
                " values(?,?,?,?,?)",
                ("fee_program_2004", CSV, len(rows),
                 datetime.datetime.now().isoformat(timespec="seconds"),
                 "数据侧交付：江西2004序列明文费用文件（181 文件/3342 行）；"
                 "加密 .DJ 标待核实未装；派生库可重建，gld.sqlite 只读"))

    n_prog = con.execute("select count(*) from fee_program_2004").fetchone()[0]
    n_row = con.execute("select count(*) from fee_row_2004").fetchone()[0]
    dist = list(con.execute(
        "select pricing_method, category, qingdan, tax_method, count(*) "
        "from fee_program_2004 group by 1,2,3,4 order by 5 desc"))
    print("fee_program_2004=%d fee_row_2004=%d" % (n_prog, n_row))
    for m, cat, qd, tax, n in dist:
        print("  %-12s %-10s %-14s %-6s 程序 %d" % (m, cat, qd or "-", tax or "-", n))

    # 19#楼（13清单 + 2004定额）可用程序
    print("\n19#楼（13清单+2004定额）候选程序：")
    for pid, f, n in con.execute(
            "select id, program_key, n_rows from fee_program_2004 "
            "where qingdan like '%13清单04定额%' and pricing_method='清单计价' "
            "and category='费用文件' order by n_rows desc limit 8"):
        print("  [%d] rows=%-3d %s" % (pid, n, f))

    # 关键费率抽查（13清单04定额·清单计价·一般计税·建筑装饰）
    print("\n关键费率抽查（清单计价 13清单04定额 一般计税 建筑装饰工程）：")
    q = ("select r.seq_no, r.description, r.base_expr, r.rate from fee_row_2004 r "
         "join fee_program_2004 p on p.id=r.program_id "
         "where p.qingdan like '%13清单04定额%' and p.pricing_method='清单计价' "
         "and p.tax_method='一般计税' and p.specialty like '%建筑装饰%' "
         "and (r.description like '%管理费%' or r.description like '%利润%' "
         "or r.description like '%安全文明%' or r.description like '%临时设施%' "
         "or r.description like '%税金%' or r.description like '%社会保险%') "
         "order by r.id limit 20")
    for seq, desc, base, rate in con.execute(q):
        print("  %-6s %-18s 基数=%-30s 费率=%s" % (seq, desc, base, rate))
    con.commit()
    con.close()

    with open(MD, "w", encoding="utf-8") as f:
        f.write("# 江西2004 序列取费程序装载报告\n\n")
        f.write("日期：%s　脚本：`tools\\engine\\load_fee_program_2004.py`\n\n"
                % datetime.date.today().isoformat())
        f.write("- 源：`out\\取费程序_江西2004.csv`（**%d 行 / %d 个明文费用文件**）\n"
                % (len(rows), len(files)))
        f.write("- 目标：`out\\gld_derived.sqlite`（引擎派生库；**gld.sqlite 只读**）\n")
        f.write("- 装载：`fee_program_2004` **%d 个程序**（一文件一程序）、"
                "`fee_row_2004` **%d 行**、`source_registry` 1 条来源\n" % (n_prog, n_row))
        f.write("- 口径：只装明文费用文件；加密 `.DJ` 由数据侧标「待核实」，未装载、不得引用。\n\n")
        f.write("## 程序分布\n\n| 计价方式 | 类别 | 清单体系 | 计税 | 程序数 |\n"
                "|---|---|---|---|---|\n")
        for m, cat, qd, tax, n in dist:
            f.write("| %s | %s | %s | %s | %d |\n"
                    % (m, cat, qd or "-", tax or "-", n))
    print("REPORT %s" % MD)
    print("LOAD_2004_RESULT=PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
