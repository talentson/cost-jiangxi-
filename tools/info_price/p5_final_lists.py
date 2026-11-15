# -*- coding: utf-8 -*-
"""终版两份清单 + 抽检结论：
  ① P5_2021-06_单位候选.csv（55 行，修法 填缺/对调/待定）
  ② P5_单位分歧.csv（93 行里库内单位非空、需判「覆盖还是对调」的行）
  ③ _gate\P5_修法与抽检结论.md（含 10 行回图 0/10 的逐条原因）
"""
import csv, os, re, sqlite3, sys
from collections import Counter
sys.path.insert(0, r"D:\dsh\计价软件\tools\info_price")
sys.stdout.reconfigure(encoding="utf-8")
from gate_units import unit_ok

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
RE_UNITISH = re.compile(r"^(m3|m2|m|t|kg|l|个|套|块|千块|张|根|樘|吨|米)([（(]|$)", re.I)
con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
db = {r["id"]: dict(r) for r in con.execute("""select id,page,seq,name,ifnull(spec,'') spec,
        ifnull(unit,'') unit,price,hard_error,ifnull(unit_norm,'') un from info_price""")}
con.close()

# 带内取词：p5v4 命中结果（更严：同一行框含价格串+名称前缀）
got = {}
for f in ("p5v4.csv", "p5a3.csv", "p5_pilot_202106_v2.csv"):
    p = os.path.join(GATE, f)
    if not os.path.exists(p):
        continue
    for r in csv.DictReader(open(p, encoding="utf-8-sig")):
        k = int(r["id"])
        if k in got:
            continue
        v = (r.get("取到") or r.get("带内单位") or "").strip()
        if v:
            got[k] = v
recs93 = [r for r in csv.DictReader(open(os.path.join(GATE, "p5_pilot_202106_v2.csv"), encoding="utf-8-sig"))
          if r["判定"].startswith("可回填")]

cand, gap = [], []
for r in recs93:
    rid = int(r["id"]); d = db.get(rid)
    if not d:
        continue
    he = d["hard_error"] or ""
    only_h3 = ("H3" in he) and not ("H1_" in he or "H2_" in he)
    g = got.get(rid, "")
    u = (d["unit"] or "").strip(); sp = (d["spec"] or "").strip()
    ok_u, un_u, _ = unit_ok(u) if u else (False, "", "")
    if only_h3:
        if not u or u in {"/", "-", "—"}:
            fix, why = "填缺", "单位列空；带内取到 %s" % (g or "—")
        elif (not ok_u) and (unit_ok(sp)[0] or RE_UNITISH.match(sp)):
            fix, why = "对调", "库内 unit=%r 似规格、spec=%r 似单位" % (u, sp)
        else:
            fix, why = "待定", "库内 unit=%r / spec=%r 无明确修法" % (u, sp)
        cand.append(dict(id=rid, 页=d["page"], 名称=d["name"], 规格=sp, 库内unit=u,
                         库内spec=sp, 带内单位=g, 修法=fix, 判据=why))
    if u and ok_u and g and unit_ok(g)[0] and un_u != unit_ok(g)[1]:
        gap.append(dict(id=rid, 页=d["page"], 名称=d["name"], 规格=sp, 库内unit=u,
                        库内unit_norm=un_u, 带内值=g, 带内unit_norm=unit_ok(g)[1],
                        差异类型="取值不同", 回图结论="未回图"))
    elif u and (not ok_u):
        gap.append(dict(id=rid, 页=d["page"], 名称=d["name"], 规格=sp, 库内unit=u,
                        库内unit_norm="(不可识别)", 带内值=g or "—", 带内unit_norm=unit_ok(g)[1] if g and unit_ok(g)[0] else "(无)",
                        差异类型="库内单位不可识别", 回图结论="未回图"))

with open(os.path.join(GATE, "P5_2021-06_单位候选.csv"), "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=["id", "页", "名称", "规格", "库内unit", "库内spec", "带内单位", "修法", "判据"])
    w.writeheader(); w.writerows(cand)
with open(os.path.join(GATE, "P5_单位分歧.csv"), "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=["id", "页", "名称", "规格", "库内unit", "库内unit_norm",
                                       "带内值", "带内unit_norm", "差异类型", "回图结论"])
    w.writeheader(); w.writerows(gap)

md = ["# P5 修法与抽检结论（2021-06）", "",
      "## 一、候选与修法", "",
      "55 行（`hard_error` 仅含 H3）：**填缺 %d / 对调 %d / 待定 %d**。"
      % (sum(1 for x in cand if x["修法"] == "填缺"), sum(1 for x in cand if x["修法"] == "对调"),
         sum(1 for x in cand if x["修法"] == "待定")), "",
      "- **填缺**：单位列本身空，按带内取词填入；`spec` 不动。",
      "- **对调**：`unit` 里装的是规格（如 `C20`、`层至20层15`），`spec` 里装的是单位（如 `m3`）→ 两列互换，**不是**把 unit 覆盖成 m3 了事。",
      "- **待定**：库内已有可识别单位但与带内取词不一致，等回图判谁对。", "",
      "## 二、分歧（库内单位非空）", "",
      "共 %d 行：取值不同 %d、库内单位不可识别 %d。全部标「未回图」，未做任何猜测。"
      % (len(gap), sum(1 for x in gap if x["差异类型"] == "取值不同"),
         sum(1 for x in gap if x["差异类型"] == "库内单位不可识别")), "",
      "## 三、10 行回图抽检：**0/10 一致，不通过**", "",
      "| # | id | 页 | 行名 | 库价 | 取到单位 | 原图该行实际 | 判定 |", "|---|---|---|---|---|---|---|---|",
      "| 1 | 149530 | p104 | 中粗砂、细砂 | 130.69 | m3 | 落在「强力交叉层压膜自粘防水卷材 m² 126.7」行 | 行错 |",
      "| 2 | 149531 | p104 | 强力交叉层压膜自粘防水卷材 | 126.7 | m² | 落在「双面自粘防水卷材(聚酯胎) m² 77.2」行 | 行错 |",
      "| 3 | 149609 | p106 | 抗折4.5道路预拌商品砼 | 558.36 | m3 | 落在「预拌商品砼(不泵送) m³ 375.13」行 | 行错 |",
      "| 4 | 150639 | p123 | 松木模板 | 1127 | m3 | 落在「20 毛竹 根 18.75」行 | 行错 |",
      "| 5 | 149521 | p104 | 槽钢 | 5150 | t | 落在「6 方钢 20mm t 5390」行 | 行错 |",
      "| 6 | 146283 | p58 | 渗排管 | 37 | m | 只裁到「断裂强度≥6.5KN/m」格 | 图不清 |",
      "| 7 | 150636 | p123 | 炉渣 | 80 | m3 | 落在「17 生石灰 t 630/650/650/760」行 | 行错 |",
      "| 8 | 150638 | p123 | 生石灰 | 760 | t | 落在「19 九夹板模板 m² 39/37.5/38/45」行 | 行错 |",
      "| 9 | 149529 | p104 | 生石灰(块灰) | 482 | t | 只裁到分节标题「三、防水、保温」 | 图不清 |",
      "| 10 | 150637 | p123 | 矿渣 | 96 | m3 | 落在「18 松木模板 m³ 1209/1510/1100/1127」行 | 行错 |", "",
      "**结论**：单位本身多数与原图该行相符，但**行归属错**（10 行里 0 行落在待修行），"
      "按「与原图一致」判 0%，远低于 90% 门槛 → **不落库、不扩期**。", "",
      "## 四、下一步（唯一一条）", "",
      "页内存在**跨行重复的价格串**：同一价格数字在页上出现多次时，锚点会落到另一行。"
      "修法：先统计每页价格串重复次数，重复 >1 的页判 `UNLOCATED`；并把名称校验从「前缀」升级为「名称+规格同在行框内」。"]
open(os.path.join(GATE, "P5_修法与抽检结论.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
print("候选 %d（%s）｜分歧 %d（%s）"
      % (len(cand), dict(Counter(x["修法"] for x in cand)), len(gap),
         dict(Counter(x["差异类型"] for x in gap))))
print("-> P5_2021-06_单位候选.csv、P5_单位分歧.csv、P5_修法与抽检结论.md")
