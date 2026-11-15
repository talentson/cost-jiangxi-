# -*- coding: utf-8 -*-
"""把缺规格抽检结果写回库与 gate.json：
  spec_empty_by_source = round(缺规格行数 × 源表空占比)   （仅抽检通过率 ≥90% 的期才允许剔分母）
  gate.json 增补：spec_missing_rate / spec_empty_by_source / spec_audit_pass / rows_dedup
用法：python apply_spec_audit.py
"""
import csv, json, os, sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
WS = r"D:\dsh\计价软件"
DB = os.path.join(WS, "out", "信息价", "info_price.sqlite")
GATE = os.path.join(WS, "out", "信息价", "_gate")
con = sqlite3.connect(DB)
cur = con.cursor()
issues = [r[0] for r in cur.execute("select issue from info_issue order by issue")]
print("%-24s %8s %8s %9s %8s" % ("issue", "rows", "缺规格行", "源表空率", "剔分母"))
for iss in issues:
    gdir = os.path.join(GATE, iss)
    sp = os.path.join(gdir, "规格空判定.csv")
    rows = cur.execute("select rows, rows_verified, rows_unverified from info_issue where issue=?", (iss,)).fetchone()
    dedup = cur.execute("select count(*) from (select distinct name,spec,unit,city from info_price where issue=?)",
                        (iss,)).fetchone()[0]
    miss_spec = cur.execute("select count(*) from info_price where issue=? and ifnull(spec,'')=''", (iss,)).fetchone()[0]
    rate = (miss_spec / rows[0]) if rows and rows[0] else 0.0
    empty_src, pass_rate = 0, None
    if os.path.exists(sp):
        d = list(csv.DictReader(open(sp, encoding="utf-8-sig")))
        if d:
            pass_rate = sum(1 for x in d if x["判定"] == "源表空") / len(d)
            if pass_rate >= 0.90:
                empty_src = int(round(miss_spec * pass_rate))
    cur.execute("""update info_issue set spec_missing_rate=?, spec_empty_by_source=?, rows_dedup=?
                   where issue=?""", (round(rate, 4), empty_src, dedup, iss))
    # gate.json 补字段
    gj = os.path.join(gdir, "gate.json")
    if os.path.exists(gj):
        g = json.load(open(gj, encoding="utf-8"))
        g.update(spec_missing_rate=round(rate, 4), spec_empty_by_source=empty_src,
                 spec_audit_pass_rate=None if pass_rate is None else round(pass_rate, 3),
                 rows_dedup=dedup, rows=rows[0])
        json.dump(g, open(gj, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("%-24s %8d %8d %9s %8d" % (iss, rows[0], miss_spec,
                                     "无抽检" if pass_rate is None else "%.0f%%" % (pass_rate * 100), empty_src))
con.commit()
print("\n== 汇总 ==")
for r in cur.execute("""select issue, rows, rows_dedup, rows_verified, rows_unverified,
                               spec_missing_rate, spec_empty_by_source
                        from info_issue order by issue"""):
    print("  %-24s rows=%-6d dedup=%-6d V=%-6d U=%-5d miss_spec=%.3f spec_empty_src=%d" % r)
con.close()
