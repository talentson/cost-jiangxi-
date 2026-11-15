# -*- coding: utf-8 -*-
"""应用 2021-06 那 13 行的处置（依据 Chief 出的 2021-06_13行处置建议.csv）
  RECOVER            -> usable=1, suspect_reason=NULL
  BACKFILL_UNIT      -> suspect_reason=UNIT_MISSING/UNIT_WRONG，仍 usable=0 等回填
  RECHECK_AFTER_UNIT -> 单位 m²→m³(推断)，重算同族同单位分布后判定
只改标记，不删行；unit 原字段不动。
"""
import csv, os, sqlite3, sys
from collections import Counter
sys.path.insert(0, r"D:\dsh\计价软件\tools\info_price")
sys.stdout.reconfigure(encoding="utf-8")
import thesaurus as T

WS = r"D:\dsh\计价软件"
DB = os.path.join(WS, "out", "信息价", "info_price.sqlite")
GATE = os.path.join(WS, "out", "信息价", "_gate")
CUR_CSV = os.path.join(GATE, "2021-06_13行处置建议.csv")
OUT_CSV = os.path.join(GATE, "2021-06_13行复评结果.csv")

con = sqlite3.connect(DB)
con.row_factory = sqlite3.Row
cur = con.cursor()


def fam_of(name, spec, unit):
    try:
        return T.info_family_of(name, spec or "", unit or "")
    except Exception:
        return "?"


# 先确认族分组已修好：水/电 不再被防水卷材、静电喷涂铝型材拖走
probe = [("水", "", "m3"), ("电", "", "kw/h"), ("电费", "", "kw/h"),
         ("防水卷材", "单层", "m2"), ("静电喷涂铝型材", "", "kg"),
         ("杉木板、枋料", "综合", "m3"), ("杉木板、枋料", "综合", "m2")]
print("== 族分组探针 ==")
fam_map = {}
for n, s, u in probe:
    f = fam_of(n, s, u)
    fam_map[(n, u)] = f
    print("  %-16s %-6s -> 族 %s" % (n, u, f))

rows = list(csv.DictReader(open(CUR_CSV, encoding="utf-8-sig")))
print("\n处置表 %d 行" % len(rows))
log, applied = [], Counter()

for r in rows:
    page, seq, name = int(r["页"]), r["序号"], r["名称"]
    spec, unit, price = r["规格"], r["单位"], float(r["价格"])
    act, code = r["处置"], r["建议原因码"]
    hit = cur.execute("""select id,name,spec,unit,price,usable,suspect_reason,unit_norm
                         from info_price where issue='2021-06' and page=? and seq=? and name=?""",
                      (page, seq, name)).fetchone()
    if hit is None:
        # 序号可能带空格/前导零，退化按 页+名称+价格 定位
        hit = cur.execute("""select id,name,spec,unit,price,usable,suspect_reason,unit_norm
                             from info_price where issue='2021-06' and page=? and name=? and abs(price-?)<0.01""",
                          (page, name, price)).fetchone()
    if hit is None:
        print("  !! 未定位 %s p%s seq%s %s" % (hit, page, seq, name))
        continue
    rid = hit["id"]
    before = (hit["usable"], hit["suspect_reason"], hit["unit_norm"])
    if act == "RECOVER":
        cur.execute("""update info_price set usable=1, suspect_reason=null, price_suspect=0
                       where id=?""", (rid,))
    elif act == "BACKFILL_UNIT":
        cur.execute("""update info_price set usable=0, suspect_reason=?
                       where id=?""", (code, rid))
    elif act == "RECHECK_AFTER_UNIT":
        # 单位推断为 m3（原文 m² 保留），价格不改，price_norm 随单位折算(1:1)
        cur.execute("""update info_price set unit_norm='m3', unit_src='推断·同族', unit_fix=1,
                              price_norm=price, suspect_reason='UNIT_WRONG'
                       where id=?""", (rid,))
    applied[act] += 1
    log.append(dict(页=page, 序号=seq, 名称=name, 规格=spec, 单位=unit, 价格=price,
                    处置=act, 原因码=code,
                    原usable=before[0], 新usable=1 if act == "RECOVER" else 0,
                    原原因=before[1]))

# 杉木板：单位改 m3 后，用同族同单位 (price_norm) 分布重判
cur.execute("""select id, price_norm from info_price
               where unit_norm='m3' and name like '%杉木%' and issue='2021-06'""")
cands = [dict(x) for x in cur.fetchall()]
samp = [x["price_norm"] for x in cands if x["price_norm"]]
if len(samp) >= 3:
    samp.sort()
    med = samp[len(samp) // 2]
    lo, hi = med / 50.0, med * 50.0
    print("\n== 杉木板 改单位后重判 == 同族 m3 样本 %d，中位 %.2f，容差 %.2f~%.2f" % (len(samp), med, lo, hi))
    for c in cands:
        ok = c["price_norm"] and lo <= c["price_norm"] <= hi
        print("   id=%s price_norm=%s -> %s" % (c["id"], c["price_norm"], "PASS" if ok else "仍超分布"))
        if ok:
            cur.execute("update info_price set usable=1, suspect_reason=null where id=?", (c["id"],))
            applied["RECHECK->RECOVER"] += 1
else:
    print("\n== 杉木板 同族 m3 样本不足（%d 条），保留 unusable 待核实" % len(samp))

con.commit()

# 复评后统计
tot = cur.execute("select count(*) from info_price where issue='2021-06'").fetchone()[0]
u1 = cur.execute("select count(*) from info_price where issue='2021-06' and usable=1").fetchone()[0]
print("\n== 复评后 ==  2021-06 共 %d 行，usable=1 %d 行" % (tot, u1))
for city in ("景德镇市", "景德镇", "景德镇市本级"):
    n = cur.execute("select count(*) from info_price where issue='2021-06' and city like ? and usable=1",
                    ("%" + city + "%",)).fetchone()[0]
    if n:
        print("   %s usable=1 %d 行" % (city, n))
nz = cur.execute("""select count(*) from info_price where issue='2021-06' and city like '%景德镇%'
                    and price_scope='CITY_市本级' and usable=1""").fetchone()[0]
print("   景德镇 市本级 usable=1 %d 行" % nz)
print("   全库 usable=1 %d 行" % cur.execute("select count(*) from info_price where usable=1").fetchone()[0])
print("   处置计数：", dict(applied))

with open(OUT_CSV, "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(log[0].keys()))
    w.writeheader()
    w.writerows(log)
print("->", OUT_CSV)
con.close()
