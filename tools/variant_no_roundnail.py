# -*- coding: utf-8 -*-
"""表-05 变体：撤圆钉（不覆盖原件）。

撤因：`圆钉 kg` 命中源头 `id 150601`（p122 序14 铁钉 5610 元/t）所在页标题为
「萍乡市新增部分地材」，属错归因（已回图+溯源确认），故把该行从命中去掉，
出 `_撤圆钉待批` 变体。（2026-11-13 已拍板：终态 9/74 = 12.162%、PROVINCE 0.00，本脚本为历史稿。）

用法：python tools\\variant_no_roundnail.py
产物：out\\projects\\real\\白改黑-合盛路\\out\\表-05_主要材料及价差_合盛路_撤圆钉待批.xlsx/.ods
      out\\reports\\表05_合盛路_五个数_撤圆钉待批.md
"""
import json
import os
import sys
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "info_price"))
from _archive_guard import guard as _t05_guard
_t05_guard("variant_no_roundnail.py")
# ARCHIVED：本脚本正文含决策前作废值（13/74、12/74、124,785.20/124,790.81），仅供历史对照，不得对外引用；终态见 out\信息价\_gate\收口_表05与13行_20261113.md

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(WS, "tools", "engine"))
sys.path.insert(0, os.path.join(WS, "tools", "reports"))

import info_price as IP            # noqa: E402
import gen_material_diff as GMD     # noqa: E402
from decimal import Decimal  # noqa: E402

PROJ = os.path.join(WS, "out", "projects", "real", "白改黑-合盛路")
OUTDIR = os.path.join(PROJ, "out")
TAG = "撤圆钉待批"
TARGET = "圆钉"
PERIOD, CITY = "2021-06", "景德镇"

ip = IP.InfoPrice()
plan = GMD.build(db=os.path.join(PROJ, "project.db"), ver="v2", period=PERIOD, ip=ip,
                 city=CITY, scopes=("CITY", "PROVINCE"))

# 1 撤圆钉：从 可算 里摘出，落 无同期信息价，并冲回分口径合计
victim = [r for r in plan["可算"] if r["name"] == TARGET]
if len(victim) != 1:
    raise SystemExit("预期恰好 1 行圆钉，实得 %d" % len(victim))
v = victim[0]
amt = Decimal(str(v["diff_amount"]))
scope = v["info_scope"]
plan["可算"] = [r for r in plan["可算"] if r is not v]
per = dict(plan["分口径价差合计"])
per[scope] = str(GMD.m2(Decimal(per[scope]) - amt))
if per[scope] in ("0.00", "0.0"):
    per.pop(scope)
plan["分口径价差合计"] = per
v.update({"status": GMD.NO_PI,
          "reason": ("错归因撤出待批：源头 id 150601（p122 序14 铁钉 5610 元/t）所在页为"
                     "「萍乡市新增部分地材」，非本市价（已回图+溯源确认）"),
          "info_price": None, "diff_price": None, "diff_amount": None,
          "info_scope": None, "matched_by": None})

plan.update(GMD.match_stats(plan))
plan["匹配率分列"] = GMD.rate_lines(plan)
plan["匹配率说明_分列"] = GMD.rate_text(plan)
plan["未覆盖五档"] = GMD.bucket_stats(plan)
plan["未匹配附表"] = GMD.write_unmatched_csv(plan, OUTDIR, "合盛路" + "_" + TAG)

# 2 出表（表头/表尾走原逻辑，文件名带后缀）
from openpyxl import Workbook  # noqa: E402
import sqlite3  # noqa: E402
con = sqlite3.connect(os.path.join(PROJ, "project.db"))
con.row_factory = sqlite3.Row
proj = dict(con.execute("select * from project limit 1").fetchone())
con.close()
wb = Workbook()
GMD._sheet(wb, "表-05", proj, plan, ip.period_label(PERIOD), "命令行 --period 指定",
           "已接入 %d 行/%s" % (ip.n_rows, os.path.basename(ip.path or "")),
           "v2", CITY, "ex_tax", GMD.coverage_text(PERIOD, proj["name"], plan, ip))
name = "表-05_主要材料及价差_合盛路_%s" % TAG
xlsx = os.path.join(OUTDIR, name + ".xlsx")
wb.save(xlsx)
ods = GMD.convert(xlsx, "ods", OUTDIR)

# 3 报告
n_city = plan["匹配率分列"]["市本级命中"]
n_prov = plan["匹配率分列"]["全省参考"]
lines = ["# 表-05 合盛路（2021-06）— **撤圆钉待批变体**", "",
         "> 本文件是与定稿版并列的**变体**（历史稿）：2026-11-13 已拍板，终态 9/74 = 12.162%、PROVINCE 0.00。", "",
         "## 撤出原因", "",
         "`圆钉 kg 4.96` 命中源头 `id 150601`（p122 序14 铁钉 5610 元/t），该页标题为"
         "「萍乡市新增部分地材」，属**错归因**（已回图+溯源确认），故撤出。", "",
         "## 五个数（撤后）", "",
         "| 指标 | 值 |", "|---|---|",
         "| 覆盖材料种数 | %d（市本级 %d / 全省 %d） |"
         % (len({r["name"] for r in plan["可算"]}), n_city, n_prov),
         "| 表-05 可算行数 | %d |" % len(plan["可算"]),
         "| 匹配率 | 市本级 %d/74 = %.1f%%｜全省 %d/74 = %.1f%%｜合计 %d/74 = %.3f%% |"
         % (n_city, plan["匹配率分列"]["市本级匹配率"], n_prov,
            plan["匹配率分列"]["全省参考率"], len(plan["可算"]),
            plan["匹配率分列"]["合计展示率"]),
         "| 未覆盖清单 | %d |" % plan["未匹配行"],
         "| 五档合计 | %d |" % (plan["需计价行"] - len(plan["可算"])), "",
         "## 分口径价差合计（不相加）", "",
         "- CITY_市本级：%s" % per.get("CITY_市本级", "-"),
         "- PROVINCE_全省：%s（撤前·已作废：124,785.20 − 圆钉 −5.61）" % per.get("PROVINCE_全省", "-"),
         "", "## 五档", "", "> 版本：%s" % GMD.BUCKET_TABLE_VERSION, "",
         "| 档 | 条数 | 占比 |", "|---|---|---|"]
for b in plan["未覆盖五档"]:
    lines.append("| %s | %s | %s |" % (b["档"], b["条数"], b["占比"]))
lines += ["", "## A10", "",
          "A10 只用市本级，n = %d（撤圆钉只影响全省口径），仍 `市本级价覆盖不足（n=%d<30）`，exit 2。"
          % (n_city, n_city)]
rp = os.path.join(WS, "out", "reports", "表05_合盛路_五个数_撤圆钉待批.md")
open(rp, "w", encoding="utf-8").write("\n".join(lines) + "\n")

print(json.dumps({"可算行": len(plan["可算"]), "市本级": n_city, "全省": n_prov,
                  "匹配率%": plan["匹配率分列"]["合计展示率"],
                  "未覆盖": plan["未匹配行"],
                  "五档合计": plan["需计价行"] - len(plan["可算"]),
                  "分口径": per}, ensure_ascii=False))
print("XLSX", xlsx)
print("ODS ", ods)
print("MD  ", rp)
