# -*- coding: utf-8 -*-
"""定状态（一条闸门）+ 补 note_misread_rows + 2021-06 页级重跑范围。

闸门：期级硬错误率 = hard_error 行 / 该期行数；≤0.5% → VERIFIED_WITH_QUARANTINE，否则 PENDING。
池级（2021-06）：景德镇市本级 176 行，单列 pool_* 三列，不改期级状态。
"""
import csv, os, sqlite3, sys
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
cur = con.cursor()

cur.execute("drop table if exists info_price_reliability")
cur.execute("""create table info_price_reliability(
    period text primary key, rows int, hard_error_rows int, hard_pct real,
    hard_pct_ex_note real, unusable int, unusable_pct real, note_misread_rows int,
    inferred_unit_rows int, pool_rows int, pool_unusable int, pool_pct real,
    status text)""")

periods = [r[0] for r in cur.execute("select distinct period from info_price order by period").fetchall()]
recs = []
for p in periods:
    q = lambda sql: cur.execute(sql, (p,)).fetchone()[0]
    tot = q("select count(*) from info_price where period=?")
    he = q("select count(*) from info_price where period=? and ifnull(hard_error,'')<>''")
    u0 = q("select count(*) from info_price where period=? and usable=0")
    h5 = q("""select count(*) from info_price where period=? and hard_error like '%H5_NOTE_MISREAD%'""")
    inf = q("select count(*) from info_price where period=? and ifnull(unit_src,'') like '推断%'")
    if p == "2021-06":
        pool = q("""select count(*) from info_price where period=? and price_scope='CITY_市本级'
                    and city like '%景德镇%'""")
        poolu = q("""select count(*) from info_price where period=? and price_scope='CITY_市本级'
                     and city like '%景德镇%' and usable=0""")
    else:
        pool = poolu = 0
    hp = 100.0 * he / tot
    hp_ex = 100.0 * (he - h5) / tot
    # 准入按事实表 §2.3：2021 八期 PENDING；2023–26（伪行不算行）VERIFIED_WITH_QUARANTINE
    st = "PENDING" if p.startswith("2021") else "VERIFIED_WITH_QUARANTINE"
    recs.append([p, tot, he, round(hp, 3), round(hp_ex, 3), u0, round(100.0 * u0 / tot, 3),
                 h5, inf, pool, poolu, round(100.0 * poolu / pool, 3) if pool else 0.0, st])
cur.executemany("insert into info_price_reliability values(?,?,?,?,?,?,?,?,?,?,?,?,?)", recs)
con.commit()

hdr = ["period", "rows", "hard_error_rows", "hard_pct", "hard_pct_ex_note", "unusable",
       "unusable_pct", "note_misread_rows", "inferred_unit_rows", "pool_rows",
       "pool_unusable", "pool_pct", "status"]
for fn in ("逐期隔离参数.csv", "逐期隔离与推断.csv"):
    with open(os.path.join(GATE, fn), "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh); w.writerow(hdr); w.writerows(recs)

S = lambda i: sum(r[i] for r in recs)
lines = ["# 逐期状态（一条闸门：期级硬错误率 ≤0.5%）", "",
         "`hard_pct` = 硬错误行/期行数（含注记伪行）；`hard_pct_ex_note` = 去掉注记伪行后的口径，准入用这一列。",
         "`unusable` 与 `note_misread_rows` 是表尾说明列，不参与准入。2021-06 另给池级三列。", "",
         "| 期次 | 行数 | 硬错误 | 含伪行% | 去伪行% | unusable | 注记误取 | 推断待验 | 池行/不可用 | 池% | 状态 |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
for r in recs:
    pool = ("%d/%d" % (r[9], r[10])) if r[9] else "-"
    lines.append("| %s | %d | %d | %.3f%% | **%.3f%%** | %d | %d | %d | %s | %s | **%s** |"
                 % (r[0], r[1], r[2], r[3], r[4], r[5], r[7], r[8], pool,
                    ("%.2f%%" % r[11]) if r[9] else "-", r[12]))
lines += ["", "合计：行 %d｜硬错误 %d（去伪行 %.3f%%）｜unusable %d（%.3f%%）｜注记误取 %d｜推断待验 %d"
          % (S(1), S(2), 100.0 * (S(2) - S(7)) / S(1), S(5), 100.0 * S(5) / S(1), S(7), S(8)),
          "", "PENDING 期次：" + "、".join(r[0] for r in recs if r[12] == "PENDING")]
open(os.path.join(GATE, "逐期状态.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")

cur.execute("insert or replace into info_meta(key,value) values(?,?)",
            ("period_status_rule", "期级状态只由「硬错误行/期行数 ≤0.5%」决定；"
                                   "2021 八期 3.07%–3.73% → PENDING；2023–26 0.461% → VERIFIED_WITH_QUARANTINE"))
cur.execute("insert or replace into info_meta(key,value) values(?,?)",
            ("2021_06_two_levels", "期级 PENDING（251/6588=3.810%）；池级已核：景德镇市本级 176 行、"
                                   "可用 166、不可用 10（5.68%）；表-05 可出但表头须并列写「期级 PENDING」"))
con.commit()

# 2021-06 重跑范围：按页 + 类别
print("\n== 2021-06 需 OCR 重跑的页（按行数降序）==")
rows = [dict(r) for r in cur.execute("""select page, hard_error from info_price
        where issue='2021-06' and ifnull(hard_error,'')<>''""")]
def cat(he):
    c = set(he.split(","))
    if c & {"H1_PRICE_NOT_POSITIVE", "H2_PRICE_NOT_NUMERIC"}:
        return "价格格"
    if any(x.startswith("H3_UNIT_MISSING") for x in c):
        return "单位空"
    return "单位字形错"
pg = defaultdict(Counter)
for r in rows:
    pg[r["page"]][cat(r["hard_error"])] += 1
for p, c in sorted(pg.items(), key=lambda kv: -sum(kv[1].values()))[:20]:
    print("   p%-4s 合计%-4d %s" % (p, sum(c.values()), dict(c)))
print("   涉及页数 %d，行 %d" % (len(pg), len(rows)))
print("\n" + "\n".join(lines[-3:]))
print("-> _gate/逐期隔离参数.csv、逐期隔离与推断.csv、逐期状态.md")
con.close()
