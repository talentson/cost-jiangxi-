# -*- coding: utf-8 -*-
"""把 2023-01 ~ 2026-09 全部期次登记为 PRE_VERTICAL_LAYOUT（禁用），2021-06 维持 VERIFIED。"""
import json
import os
import sqlite3

WS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(WS, "out", "信息价", "info_price.sqlite")
REG = os.path.join(WS, "out", "信息价", "城市列位校验.json")

rows = open  # placeholder
con = sqlite3.connect("file:%s?mode=ro" % DB.replace("\\", "/"), uri=True)
periods = [r[0] for r in con.execute("select distinct period from info_price "
                                    "where period is not null order by period")]
con.close()

data = json.load(open(REG, encoding="utf-8"))
ps = data.setdefault("periods", {})
n = 0
for p in periods:
    if p.startswith("2021"):
        continue
    if p in ps:
        continue
    ps[p] = {
        "status": "PENDING",
        "reason_code": "PRE_VERTICAL_LAYOUT",
        "note": "该期缺竖版分市表整段（后段 p21–p128 单市表未解析），行数与城市价待补入后重跑；"
                "涉及本期的城市价一律禁用，不作定稿。",
        "checked_by": "数据侧",
        "checked_at": "2026-11-11",
    }
    n += 1
ps.setdefault("2021-06", {"status": "VERIFIED"})
data["_登记说明"] = ("periods[期次].status：VERIFIED=城市列位已核可用；"
                    "PENDING=不可用（reason_code 给出原因）。"
                    "未登记的期次按 PENDING 处理。")
with open(REG, "w", encoding="utf-8") as fh:
    json.dump(data, fh, ensure_ascii=False, indent=2)
print("登记 %d 期 → %s" % (n, REG))
print("VERIFIED:", [k for k, v in ps.items() if v.get("status") == "VERIFIED"])
