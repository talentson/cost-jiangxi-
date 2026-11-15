# -*- coding: utf-8 -*-
"""合盛路五个数（含命中行/覆盖种数/换算条数/未覆盖清单/可算行）+ 匹配统计。"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "engine"))
sys.path.insert(0, os.path.join(HERE, "reports"))

import info_price as IP  # noqa: E402
import gen_material_diff as G  # noqa: E402

DB = r"out\projects\real\白改黑-合盛路\project.db"
ip = IP.InfoPrice()
plan = G.build(db=DB, ver="v2", period="2021-06", ip=ip, city="景德镇",
        scopes=("CITY", "PROVINCE"))
plan.update(G.match_stats(plan))

con = ip._con()
n_city = con.execute(
    "select count(*) from info_price where issue='2021-06' and city='景德镇' "
    "and price_scope='CITY_市本级'").fetchone()[0]
n_kind = con.execute(
    "select count(distinct name) from info_price where issue='2021-06' "
    "and city='景德镇' and price_scope='CITY_市本级'").fetchone()[0]
con.close()

ok = plan["可算"]
names = {r["name"] for r in ok}
conv = [r for r in ok if (r.get("convert") or {}).get("factor") not in (None, 1.0)]
scoped = {}
for r in ok:
    scoped.setdefault(r.get("price_scope") or "-", []).append(r["name"])

print("=== 五个数 ===")
print("① 市本级命中行（库内本期本城市） =", n_city)
print("② 覆盖材料种数（可算行去重名称） =", len(names))
print("③ 换算命中条数 =", len(conv), [r["name"] for r in conv])
print("④ 未覆盖清单条数 =", plan.get("未匹配行"))
print("⑤ 表-05 可算行数 =", len(ok))
print()
print("匹配统计：", {k: plan[k] for k in ("需计价行", "已匹配行", "未匹配行",
                                        "无用量行", "非材料项行", "本表匹配率")})
print("分口径价差合计：", plan.get("分口径价差合计"))
print("价差合计：", plan.get("价差合计"))
print("价差行数>0 的种数：", len([r for r in ok if float(r["diff_amount"] or 0) != 0]))
print()
print("可算明细：")
for r in ok:
    print("  %-24s %-6s 定额%9s 信息%9s 价差%9s 金额%14s %s" % (
        r["name"], r["unit"], r["budget_price"], r["info_price"],
        r["diff_price"], r["diff_amount"], r.get("price_scope")))
