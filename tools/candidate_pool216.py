# -*- coding: utf-8 -*-
"""池 216 复算候选（只读库、只写候选目录，不动正式件与 _gate）。

背景：`bak_unitL_20261112_101729` 时 2021-06 景德镇 CITY 池 = 176（可用 166 / 不可用 10）；
现库 = 216（可用 194 / 不可用 22），差 40 行全是 p108 一页由 `全省/PROVINCE_全省`
重判为 `景德镇/CITY_市本级`（`city_fix_note='TITLE_p108'`）。
正式件（11-13 09:18 生成）抬头仍写 176，故做一版候选复算。

产物只落 `out\\_candidate_216_20261114\\` 与 `out\\reports\\表05_池216复算_20261114.md`。
"""
import csv
import json
import os
import sys
from decimal import Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(WS, "tools", "engine"))
sys.path.insert(0, os.path.join(WS, "tools", "reports"))

import info_price as IP            # noqa: E402
import gen_material_diff as GMD     # noqa: E402

PROJ = os.path.join(WS, "out", "projects", "real", "白改黑-合盛路")
CAND = os.path.join(WS, "out", "_candidate_216_20261114")
REPORT = os.path.join(WS, "out", "reports", "表05_池216复算_20261114.md")
BASE_JSON = os.path.join(WS, "out", "信息价", "_gate", "表05_合盛路_五个数.json")
PERIOD, CITY = "2021-06", "景德镇"

os.makedirs(CAND, exist_ok=True)
# 不动 _gate：build() 内的 SCOPE_SUSPECT 写入改成 no-op
GMD.write_scope_suspects = lambda rows, period: None

ip = IP.InfoPrice()
con = ip._con()
q = lambda sql, a=(): con.execute(sql, a).fetchone()[0]
pool = q("select count(*) from info_price where period=? and city=? and price_scope like 'CITY%'",
         (PERIOD, CITY))
usable = q("select count(*) from info_price where period=? and city=? and price_scope like 'CITY%' "
           "and usable=1", (PERIOD, CITY))
p108 = [dict(r) for r in con.execute(
    "select id,name,spec,unit,price,page,seq,city,price_scope,usable,city_fix_note "
    "from info_price where period=? and city=? and price_scope like 'CITY%' "
    "and (city_fix_note like '%p108%' or page=108) order by id", (PERIOD, CITY))]
con.close()

plan = GMD.build(db=os.path.join(PROJ, "project.db"), ver="v2", period=PERIOD, ip=ip,
                 city=CITY, scopes=("CITY", "PROVINCE"))
plan.update(GMD.match_stats(plan))
plan["匹配率分列"] = GMD.rate_lines(plan)
plan["匹配率说明_分列"] = GMD.rate_text(plan)
plan["未覆盖五档"] = GMD.bucket_stats(plan)
plan["未匹配附表"] = GMD.write_unmatched_csv(plan, CAND, "合盛路_候选216")

# 候选表（独立目录，不覆盖正式件）
from openpyxl import Workbook  # noqa: E402
import sqlite3  # noqa: E402
cc = sqlite3.connect(os.path.join(PROJ, "project.db"))
cc.row_factory = sqlite3.Row
proj = dict(cc.execute("select * from project limit 1").fetchone())
cc.close()
wb = Workbook()
GMD._sheet(wb, "表-05", proj, plan, ip.period_label(PERIOD), "候选复算 2026-11-14",
           "已接入 %d 行/%s" % (ip.n_rows, os.path.basename(ip.path or "")),
           "v2", CITY, "ex_tax", GMD.coverage_text(PERIOD, proj["name"], plan, ip))
cx = os.path.join(CAND, "表-05_主要材料及价差_合盛路_候选216.xlsx")
wb.save(cx)
GMD.convert(cx, "ods", CAND)

base = json.load(open(BASE_JSON, encoding="utf-8"))
b5 = base["五个数"]
bstat = base["匹配统计"]
new_hits = [r for r in plan["可算"]]
p108_names = {x["name"] for x in p108}
new_from_108 = [r for r in new_hits if r["name"] in p108_names]

def s(x):
    return str(x)

rows_out = [
    ("价源池（景德镇 CITY）", s(b5.get("市本级命中行(池)")), str(pool)),
    ("其中可用 usable=1", s(b5.get("市本级可用行(usable=1)")), str(usable)),
    ("表-05 可算行", s(b5.get("表05可算行数")), str(len(plan["可算"]))),
    ("覆盖材料种数", s(b5.get("覆盖材料种数")), str(len({r["name"] for r in plan["可算"]}))),
    ("需计价行", s(bstat.get("需计价行")), s(plan["需计价行"])),
    ("未覆盖清单条数", s(b5.get("未覆盖清单条数")), s(plan["未匹配行"])),
    ("五档合计", s(sum(x["条数"] for x in GMD.bucket_stats(
        GMD.build(db=os.path.join(PROJ, "project.db"), ver="v2", period=PERIOD, ip=ip,
                  city=CITY, scopes=("CITY", "PROVINCE"))))), "见下表（本行以本次五档合计为准）"),
    ("CITY_市本级价差合计", (base.get("分口径价差合计") or {}).get("CITY_市本级", "-"),
     plan["分口径价差合计"].get("CITY_市本级", "-")),
    ("PROVINCE_全省价差合计", (base.get("分口径价差合计") or {}).get("PROVINCE_全省", "0（键缺）"),
     plan["分口径价差合计"].get("PROVINCE_全省", "0（键缺）")),
]

five = {"池": pool, "可用": usable, "可算行": len(plan["可算"]),
        "覆盖种数": len({r["name"] for r in plan["可算"]}),
        "需计价": plan["需计价行"], "未覆盖": plan["未匹配行"],
        "分口径": plan["分口径价差合计"],
        "五档": {b["档"]: b["条数"] for b in plan["未覆盖五档"]},
        "五档版本": GMD.BUCKET_TABLE_VERSION}
json.dump(five, open(os.path.join(CAND, "候选216_五个数.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=2)

# 判定
old_hits = int(b5.get("表05可算行数") or 0)
judge = ("命中与价差都未变" if len(plan["可算"]) == old_hits
         and plan["分口径价差合计"].get("CITY_市本级") ==
         (base.get("分口径价差合计") or {}).get("CITY_市本级")
         else "命中或价差发生变化，需重出正式件")

lines = ["# 表-05 价源池 216 复算（候选，2026-11-14）", "",
         "> 只读库、只写本候选目录；正式件与 `_gate` 产物未动。", "",
         "## 事实链", "",
         "- `bak_unitL_20261112_101729`：2021-06 景德镇 CITY 池 **176**（可用 166 / 不可用 10）",
         "- 现库：**%d**（可用 %d / 不可用 %d）" % (pool, usable, pool - usable),
         "- 差 %d 行全在 p108 一页，由 `全省/PROVINCE_全省` 重判为 `景德镇/CITY_市本级`（`city_fix_note='TITLE_p108'`）；总行数 271,505 未变",
         "- 正式件生成于 11-13 09:18，抬头仍写 176，早于本次归属落地", "",
         "## 逐项 delta", "",
         "| 指标 | 旧（176 口径） | 新（%d 口径） |" % pool, "|---|---|---|"]
for a, b, c in rows_out:
    lines.append("| %s | %s | %s |" % (a, b, c))
lines += ["", "## 五档（新口径）", "", "| 档 | 条数 | 占比 |", "|---|---|---|"]
for b in plan["未覆盖五档"]:
    lines.append("| %s | %s | %s |" % (b["档"], b["条数"], b["占比"]))
lines += ["", "## p108 重判材料是否新命中", "",
          "- p108 归属到景德镇的行：**%d** 行；其中与项目材料同名并新进入可算的：**%d** 条"
          % (len(p108), len(new_from_108))]
for r in new_from_108:
    lines.append("  - %s %s：信息价 %s，价差单价 %s，价差合计 %s"
                 % (r["name"], r["unit"], r["info_price"], r["diff_price"], r["diff_amount"]))
if not new_from_108:
    lines.append("  - （无）p108 材料未进入本工程匹配（项目材料名与 p108 品种无交集，或规格/单位不匹配）")
lines += ["", "## 判定", "", "**%s**" % judge, ""]
open(REPORT, "w", encoding="utf-8").write("\n".join(lines) + "\n")

print(json.dumps({"池": pool, "可用": usable, "可算": len(plan["可算"]),
                  "未覆盖": plan["未匹配行"], "五档": five["五档"],
                  "分口径": plan["分口径价差合计"], "判定": judge,
                  "p108行": len(p108), "p108新命中": len(new_from_108)},
                 ensure_ascii=False))
print("候选目录", CAND)
print("报告", REPORT)
