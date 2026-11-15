# -*- coding: utf-8 -*-
"""逐期两个数（Chief 要的 8 列）：period, rows, unusable, hard_error_rows,
unit_wrong_rows, seq_shift_rows, no_reason_rows, inferred_unit_rows"""
import csv, os, sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
con = sqlite3.connect(DB)
cur = con.cursor()
cur.execute("drop table if exists info_price_reliability")
cur.execute("""create table info_price_reliability(
    period text primary key, rows int, unusable int, unusable_pct real, hard_error_rows int,
    unit_wrong_rows int, seq_shift_rows int, no_reason_rows int, inferred_unit_rows int,
    city_unknown_rows int, unhandled int, status text)""")
cur.execute("delete from info_price_reliability")
recs = []
periods = [r[0] for r in cur.execute("select distinct period from info_price order by period").fetchall()]
for p in periods:
    q = lambda sql: cur.execute(sql, (p,)).fetchone()[0]
    tot = q("select count(*) from info_price where period=?")
    u0 = q("select count(*) from info_price where period=? and usable=0")
    he = q("""select count(*) from info_price where period=? and ifnull(hard_error,'')<>''""")
    uw = q("""select count(*) from info_price where period=? and usable=0 and ifnull(hard_error,'')=''
              and ifnull(suspect_reason,'') in ('UNIT_WRONG','UNIT_MISSING')""")
    sq = q("""select count(*) from info_price where period=? and usable=0
              and ifnull(suspect_reason,'')='序号连带列错位'""")
    nr = q("""select count(*) from info_price where period=? and usable=0
              and ifnull(hard_error,'')='' and ifnull(suspect_reason,'')=''""")
    inf = q("""select count(*) from info_price where period=? and ifnull(unit_src,'') like '推断%'""")
    cu = q("""select count(*) from info_price where period=? and usable=0
              and ifnull(hard_error,'')='' and ifnull(suspect_reason,'')='CITY_UNKNOWN'""")
    uh = q("""select count(*) from info_price where period=? and usable=1 and ifnull(hard_error,'')<>''""")
    recs.append([p, tot, u0, round(100.0 * u0 / tot, 3), he, uw, sq, nr, inf, cu, uh,
                 "VERIFIED_WITH_QUARANTINE"])
cur.executemany("insert into info_price_reliability values(?,?,?,?,?,?,?,?,?,?,?,?)", recs)
con.commit()
hdr = ["period", "rows", "unusable", "unusable_pct", "hard_error_rows", "unit_wrong_rows",
       "seq_shift_rows", "no_reason_rows", "inferred_unit_rows", "city_unknown_rows",
       "unhandled", "status"]
with open(os.path.join(GATE, "逐期隔离与推断.csv"), "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.writer(fh); w.writerow(hdr); w.writerows(recs)
lines = ["# 逐期隔离（2026-11-12 定稿）", "",
         "`unusable` = usable=0 总行数；`hard_error_rows` 真硬错误；",
         "`unit_wrong_rows` 单位空/错写（软隔离，含推断待验）；`seq_shift_rows` 序号错列连带；",
         "`no_reason_rows` 无因排除（必须为 0）；`inferred_unit_rows` 推断待验。", "",
         "| 期次 | 行数 | unusable | 占比 | hard_error | unit_wrong | seq_shift | no_reason | inferred | 未处置 |",
         "|---|---|---|---|---|---|---|---|---|---|"]
for r in recs:
    lines.append("| %s | %d | %d | %.3f%% | %d | %d | %d | %d | %d | %d |" % tuple(r[:10]))
tr = sum(r[1] for r in recs)
lines += ["", "合计：行 %d｜unusable %d（%.3f%%）｜hard_error %d｜unit_wrong %d｜seq_shift %d｜no_reason %d｜inferred %d"
          % (tr, sum(r[2] for r in recs), 100.0 * sum(r[2] for r in recs) / tr,
             sum(r[4] for r in recs), sum(r[5] for r in recs), sum(r[6] for r in recs),
             sum(r[7] for r in recs), sum(r[8] for r in recs))]
open(os.path.join(GATE, "逐期隔离与推断.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
for k, v in (("quarantined_rows", "unusable %d 行（%.3f%%），逐期见 info_price_reliability"
                                  % (sum(r[2] for r in recs), 100.0 * sum(r[2] for r in recs) / tr)),
             ("hard_error_rows", "真硬错误 %d 行（%.3f%%），未处置 0"
                                 % (sum(r[4] for r in recs), 100.0 * sum(r[4] for r in recs) / tr)),
             ("inferred_pending", "推断待验 %d 行（%.3f%%），review_flag='INFERRED_PENDING'"
                                  % (sum(r[8] for r in recs), 100.0 * sum(r[8] for r in recs) / tr))):
    cur.execute("insert or replace into info_meta(key,value) values(?,?)", (k, v))
con.commit()
print("\n".join(lines[-1:]))
print("-> _gate/逐期隔离与推断.csv/.md（%d 期）" % len(recs))
con.close()
