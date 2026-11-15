# -*- coding: utf-8 -*-
"""复核 meta / reliability / json 三处是否同步。只读。"""
import json, sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
c = sqlite3.connect(r"D:\dsh\计价软件\out\信息价\info_price.sqlite")
for k in ("quarantined_rows", "hard_error_rows", "usable_rule", "quarantine6_20261114"):
    v = c.execute("select value from info_meta where key=?", (k,)).fetchone()
    print("%s =\n  %s\n" % (k, v[0] if v else "（缺）"))
print("== 受影响期的 reliability ==")
for r in c.execute("""select period,rows,unusable,unusable_pct,hard_error_rows,price_parse_err_rows,source_print_err_rows
                      from info_price_reliability where price_parse_err_rows>0 or source_print_err_rows>0"""):
    print("  ", r)
d = json.load(open(r"D:\dsh\计价软件\out\信息价\城市列位校验.json", encoding="utf-8"))
print("\njson period 条目数", len(d["periods"]), "｜键：", list(d)[:8])
print("json 新注记：", d.get("_quarantine6_20261114", "（缺）")[:110])
for p in ("2021-08", "2021-09", "2021-10", "2024-03", "2024-04"):
    r = c.execute("select unusable,unusable_pct from info_price_reliability where period=?", (p,)).fetchone()
    j = d["periods"].get(p, {})
    print("  %s 库(%s,%s) json(%s,%s)" % (p, r[0], r[1], j.get("quarantined_rows"), j.get("quarantined_pct")))
c.close()
