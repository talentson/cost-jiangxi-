# -*- coding: utf-8 -*-
"""核对 info_meta 是否已有 CITY_UNKNOWN 规则行，并打印当前口径关键值。"""
import sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
c = sqlite3.connect(r"D:\dsh\计价软件\out\信息价\info_price.sqlite")
cur = c.cursor()
got = dict(cur.execute("select key,value from info_meta").fetchall())
for k in ("city_unknown_rule", "pseudo_rows", "quarantined_rows", "hard_error_rows",
          "inferred_pending", "hard_gate_unhandled", "period_status_rule"):
    print("  %-22s %s" % (k, got.get(k, "（缺）")))
if "city_unknown_rule" not in got:
    cur.execute("insert or replace into info_meta(key,value) values(?,?)",
                ("city_unknown_rule", "CITY_UNKNOWN 行须先定城市才可用，不得按省会或邻市代填"))
    c.commit()
    print("  → 已补写 city_unknown_rule")
q = lambda s: cur.execute(s).fetchone()[0]
print("\n2021-06：隔离 %d = 硬错误 %d + 单位缺失 %d + 单位错写 %d + 序号 %d + 城市未知 %d"
      % (q("select count(*) from info_price where issue='2021-06' and usable=0"),
         q("select count(*) from info_price where issue='2021-06' and ifnull(hard_error,'')<>''"),
         q("""select count(*) from info_price where issue='2021-06' and usable=0
              and ifnull(hard_error,'')='' and suspect_reason='UNIT_MISSING'"""),
         q("""select count(*) from info_price where issue='2021-06' and usable=0
              and ifnull(hard_error,'')='' and suspect_reason='UNIT_WRONG'"""),
         q("""select count(*) from info_price where issue='2021-06' and usable=0
              and ifnull(hard_error,'')='' and suspect_reason='序号连带列错位'"""),
         q("""select count(*) from info_price where issue='2021-06' and usable=0
              and ifnull(hard_error,'')='' and suspect_reason='CITY_UNKNOWN'""")))
c.close()
