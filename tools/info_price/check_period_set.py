# -*- coding: utf-8 -*-
"""period 与 CSV 集合比对 + 非法 period 自检（Chief 要求，入库末尾必跑）。
CSV 侧用 csv_v3（2023–26）与 csv_2021（2021 在库期）；
库里 period 是唯一事实源，出现差异即报错并列出。
"""
import glob, os, re, sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
WS = r"D:\dsh\计价软件"
DB = os.path.join(WS, "out", "信息价", "info_price.sqlite")
RE_Q = re.compile(r"(\d{4})年第(\d{1,2})期")
RE_YM = re.compile(r"^(\d{4})-(\d{1,2})$")


def period_of(s):
    m = RE_Q.search(s or "")
    if m:
        return "%s-%02d" % (m.group(1), int(m.group(2)))
    m = RE_YM.match((s or "").strip())
    return "%s-%02d" % (m.group(1), int(m.group(2))) if m else "UNKNOWN"


con = sqlite3.connect("file:" + DB + "?mode=ro", uri=True)
cur = con.cursor()
bad = cur.execute("""select count(*) from info_price
                     where period is null or period not glob '[0-9][0-9][0-9][0-9]-[0-9][0-9]'""").fetchone()[0]
print("非法 period 行数 = %d（必须 0）" % bad)
db_p = {r[0] for r in cur.execute("select distinct period from info_price")}
csv_p = set()
for d in ("csv_v3", "csv_2021"):
    for p in glob.glob(os.path.join(WS, "out", "信息价", d, "*.csv")):
        if p.endswith(".unverified.csv"):
            continue
        nm = os.path.basename(p)[:-4]
        if re.search(r"\.v\d+$", nm):
            nm = re.sub(r"\.v\d+$", "", nm)
        csv_p.add(period_of(nm))
csv_p.discard("UNKNOWN")
print("库里 period %d 个；CSV 侧 period %d 个" % (len(db_p), len(csv_p)))
only_db = sorted(db_p - csv_p)
only_csv = sorted(csv_p - db_p)
print("只在库、无 CSV：", only_db or "无")
print("只在 CSV、未入库（出库期）：", only_csv or "无")
print("period 冲突：", cur.execute("""select period, count(distinct issue) c from info_price
                                     group by period having c>1""").fetchall() or "无")
print("2026-06 行数 =", cur.execute("select count(*) from info_price where period='2026-06'").fetchone()[0])
print("全库 %d 期 / %d 行" % (cur.execute("select count(distinct period) from info_price").fetchone()[0],
                            cur.execute("select count(*) from info_price").fetchone()[0]))
con.close()
