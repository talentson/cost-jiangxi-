# -*- coding: utf-8 -*-
"""收尾核对：18 列 CSV 恒等式、月类 6 行恢复、2021-06 硬错误分类。"""
import csv, sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
CSV = r"D:\dsh\计价软件\out\信息价\_gate\逐期隔离与推断.csv"
con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
cur = con.cursor()

hdr = next(csv.reader(open(CSV, encoding="utf-8-sig")))
print("列数 %d：%s" % (len(hdr), ",".join(hdr)))
ov_by = dict(cur.execute("""select period, count(*) from info_price where hard_error like '%H3_%'
                            and hard_error like '%H5_%' group by period""").fetchall())
bad = 0
for r in csv.DictReader(open(CSV, encoding="utf-8-sig")):
    six = sum(int(r[k]) for k in ("hard_error_rows", "unit_missing_rows", "unit_wrong_rows",
                                  "seq_shift_rows", "city_unknown_rows", "no_reason_rows"))
    pure = int(r["note_misread_rows"]) - ov_by.get(r["period"], 0)
    if six + max(0, pure) != int(r["unusable"]):
        bad += 1
print("逐期六项+纯注记 == unusable：%s（%d/53）" % ("PASS" if bad == 0 else "FAIL %d 期" % bad, 53 - bad))

print("\n月类 6 行：")
for r in cur.execute("""select id,page,name,unit,city,usable,ifnull(hard_error,'') he,
                        ifnull(suspect_reason,'') sr from info_price where id between 145680 and 145685"""):
    print("   %s p%s %-8s 单位%-4r %-4s usable=%s he=%s 原因=%s"
          % (r["id"], r["page"], r["name"], r["unit"], r["city"], r["usable"], r["he"] or "-", r["sr"] or "-"))

q = lambda s: cur.execute(s).fetchone()[0]
print("\n2021-06 硬错误 %d：" % q("select count(*) from info_price where issue='2021-06' and ifnull(hard_error,'')<>''")
      )
for k, v in cur.execute("""select case when ifnull(hard_error,'') like '%H1_%' or ifnull(hard_error,'') like '%H2_%'
                              then '价格非正/非数值'
                              when ifnull(hard_error,'') like '%H3_UNIT_MISSING%' then '单位为空'
                              else '单位不可识别（列位串格）' end k, count(*)
                           from info_price where issue='2021-06' and ifnull(hard_error,'')<>'' group by k"""):
    print("   %-22s %d" % (k, v))
con.close()
