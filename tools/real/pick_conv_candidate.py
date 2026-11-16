# -*- coding: utf-8 -*-
"""从「有真实规则 ∩ 引擎可取基价」的交集里挑一条能被 apply-conv 挂上的定额。

判据：target 恰为「人工」（可直接验 ΔU = 人工费×(k−1)）、单位系数非 0、
      ConvSelector.list_available(series, book, code) 能列出规则。
"""
import os
import sqlite3
import sys

WS = r"D:\dsh\计价软件"
sys.path.insert(0, os.path.join(WS, "tools", "engine"))
sys.path.insert(0, os.path.join(WS, "tools"))

import quota_lib  # noqa: E402
from conv_selector import ConvSelector  # noqa: E402

g = sqlite3.connect("file:%s?mode=ro" % os.path.join(WS, "out", "gld.sqlite").replace("\\", "/"),
                    uri=True)
g.row_factory = sqlite3.Row
q = sqlite3.connect("file:%s?mode=ro" % os.path.join(WS, "out", "sjms_quota.sqlite").replace("\\", "/"),
                    uri=True)
q.row_factory = sqlite3.Row
codes = {r[0] for r in q.execute('select "编号" from quota')}

rows = g.execute("""
  select n.code, n.name, s.series, s.book, s.target, s.coef, s.conv_name, s.rec_id
  from std_conv_struct s join norm_item n
    on n.series=s.series and n.book=s.book and n.rec_id=s.rec_id
  where s.target = '人工' and s.coef is not null and s.coef <> ''
  order by n.code limit 4000""").fetchall()

sel = ConvSelector()
found = []
seen = set()
for r in rows:
    c = r["code"]
    if c in seen or c not in codes:
        continue
    seen.add(c)
    qi = quota_lib.lookup(c)
    if not qi:
        continue
    if str(qi["unit_factor"]) in ("0", "0.0", "0.00"):
        continue
    if qi["labor"] in ("0", "0.0", ""):
        continue
    try:
        res = sel.list_available(r["series"], r["book"], c)
    except Exception as e:
        print("  %s list_available 异常：%s" % (c, e))
        continue
    if res.get("count"):
        found.append((r, qi, res))
        print("★ %s | %s" % (c, r["name"]))
        print("   series=%s" % r["series"])
        print("   book=%s" % r["book"])
        print("   库=%s 单位系数=%s 人工=%s 材料=%s 机械=%s 单位=%s"
              % (qi["lib"], qi["unit_factor"], qi["labor"], qi["material"],
                 qi["machine"], qi["unit"]))
        print("   可用规则 %d 条：%s" % (res["count"], [x["rule_uid"] for x in res["rules"]][:3]))
        print("   首条：%s" % res["rules"][0])
        if len(found) >= 5:
            break
print("=" * 70)
print("候选可用 %d 条" % len(found))
if found:
    r, qi, res = found[0]
    print("PICK_CODE=%s" % r["code"])
    print("PICK_SERIES=%s" % r["series"])
    print("PICK_BOOK=%s" % r["book"])
    print("PICK_RULE_UID=%s" % res["rules"][0]["rule_uid"])
    print("PICK_LABOR=%s PICK_COEF=%s" % (qi["labor"], res["rules"][0]["coef"]))
print("PICK_DONE")
