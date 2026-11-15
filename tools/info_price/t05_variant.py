# -*- coding: utf-8 -*-
"""生成 表-05_归属修正待批 变体（只备不动，不写库）。

输入：_gate\表05_合盛路_五个数.json 的 13 条可算明细 + 四条命中的新归属。
输出：_gate\表05_归属修正待批.md、_gate\表05_归属修正待批.json
"""
import json, os, sys
from decimal import Decimal as D
sys.stdout.reconfigure(encoding="utf-8")
from _archive_guard import guard as _t05_guard
_t05_guard("t05_variant.py")
# ARCHIVED：本脚本正文含决策前作废值（13/74、12/74、124,785.20/124,790.81），仅供历史对照，不得对外引用；终态见 out\信息价\_gate\收口_表05与13行_20261113.md

GATE = r"D:\dsh\计价软件\out\信息价\_gate"
base = json.load(open(os.path.join(GATE, "表05_合盛路_五个数.json"), encoding="utf-8"))
detail = base["可算明细"]
assert len(detail) == 13

HITS = {
    "圆钉": dict(id=150601, issue="2021-06", page="122", seq="14", row="铁钉 t 5610.0 含税13%",
                 city="萍乡", kind="某市新增地材", d=0, ev="页标题「2021年6月萍乡市新增部分地材信息参考价」"),
    "电焊条 L-60 φ3.2": dict(id=148795, issue="2021-06", page="76", seq="51", row="电焊条 3.2# kg 4.3 含税13%",
                          city="南昌", kind="某市汇总表", d=6, ev="段首 p70「2021年6月南昌市工程常用地方材料价格汇总表」，p76 序号 34–47 连续，p84 起为九江各县竖排块"),
    "石屑": dict(id=148821, issue="2021-06", page="77", seq="8", row="石屑 m3 142.0 含税3%",
               city="南昌", kind="某市汇总表", d=7, ev="同上段（p70–p83），p77 为段内「市政材料」子表，序号 1–18"),
    "标准砖 240×115×53": dict(id=149404, issue="2021-06", page="87", seq="14", row="名称字段 240×115x53 千块 420.0 含税3% → 420/1.03=407.77",
                          city="九江", kind="某市新增地材", d=0, ev="页标题「2021年6月九江市新增部分地材信息参考价」"),
}

prov = [r for r in detail if r["口径"] == "PROVINCE_全省"]
city = [r for r in detail if r["口径"] == "CITY_市本级"]
assert len(prov) == 4 and len(city) == 9

tot_prov = sum(D(r["价差合计"]) for r in prov)
tot_city = sum(D(r["价差合计"]) for r in city)
print("原：命中 %d，CITY %s，PROVINCE %s" % (len(detail), tot_city, tot_prov))

# 全撤 4 条
strict_prov = D("0")
strict_hits = 9
strict_uncovered = 57 + 4
# 保守：只撤 A 级（本页自带标题）两条
A_keys = [k for k, v in HITS.items() if v["d"] == 0]
keep = [r for r in prov if r["材料"] not in A_keys]
cons_prov = sum(D(r["价差合计"]) for r in keep)
cons_prov_s = "{:,.2f}".format(cons_prov)
cons_hits = 13 - len(A_keys)
cons_uncovered = 57 + len(A_keys)

out = {
    "期间": "2021-06", "城市": "景德镇（合盛路）",
    "状态": "待批（不写库、不动原件、不动 _撤圆钉待批）",
    "新归属": {r["材料"]: HITS[r["材料"]] for r in prov},
    "原值": {"命中": 13, "CITY_市本级": str(tot_city), "PROVINCE_全省": str(tot_prov),
             "未覆盖": 57, "五档合计": 61},
    "变体_严格_四条全撤": {"命中": strict_hits, "命中率": "9/74 = %.3f%%" % (9 / 74 * 100),
                    "CITY_市本级": str(tot_city), "PROVINCE_全省": str(strict_prov),
                    "未覆盖": strict_uncovered, "五档合计": strict_uncovered + strict_hits},
    "变体_保守_只撤A级两条": {"命中": cons_hits, "命中率": "%d/74 = %.3f%%" % (cons_hits, cons_hits / 74 * 100),
                       "CITY_市本级": str(tot_city), "PROVINCE_全省": str(cons_prov),
                       "未覆盖": cons_uncovered, "五档合计": cons_uncovered + cons_hits,
                       "撤出项": A_keys, "保留项": [r["材料"] for r in keep]},
}
p = os.path.join(GATE, "表05_归属修正待批.json")
json.dump(out, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

md = []
A = md.append
A("# 表-05 归属修正变体（待批，不写库）")
A("")
A("> 针对 `2021-06` 景德镇「合盛路」表-05。原件、`_撤圆钉待批` 均不动；本文件只是**另一版算账**。")
A(">")
A("> **2026-11-13 已定案**：采用本件「严格·四条全撤」，终态 **9/74 = 12.162%**、`PROVINCE_全省 0.00`、`CITY_市本级 893,181.55`。下表「现值」列是撤前旧口径（13/74 = 17.6%、全省 124,785.20），仅历史复算，不得对外引用。")
A("")
A("## 一、四条全省命中的新归属（逐条到 id）")
A("")
A("| 材料 | 信息价（除税） | 定额价 | 价差合计 | 源头 id | 页 | 序 | 库内原值 | 页标题 / 段证据 | **新归属** | 真全省？ |")
A("|---|---|---|---|---|---|---|---|---|---|---|")
for r in prov:
    h = HITS[r["材料"]]
    A("| %s | %s | %s | %s | **%d** | %s %s | %s | %s | %s | **%s** | **否** |"
      % (r["材料"], r["信息价"], r["定额价"], r["价差合计"], h["id"], h["issue"], h["page"], h["seq"],
         h["row"], h["ev"], h["city"]))
A("")
A("换算链复算（都对，错的是归属不是换算）：")
A("- 圆钉 `5610 ÷ 1.13 ÷ 1000 = 4.96` ✓（p122 序14 铁钉 t 5610）")
A("- 电焊条 `4.3 ÷ 1.13 = 3.805 → 3.81` ✓（p76 序51 电焊条 3.2#）")
A("- 石屑 `142 ÷ 1.03 = 137.864 → 137.86` ✓（p77 序8 石屑 m3 142）")
A("- 标准砖 `420 ÷ 1.03 = 407.767 → 407.77` ✓（p87 序14，库内该行名称字段就是 `240×115x53`，与表-05 别名一致）")
A("")
A("## 二、两条变体（市本级都不动）")
A("")
A("| 口径 | 现值 | 严格：4 条全撤 | 保守：只撤 A 级 2 条 |")
A("|---|---|---|---|")
A("| 命中（撤前·已作废） | 13/74 = 17.568%% | **9/74 = %.3f%%** | %d/74 = %.3f%% |" % (9 / 74 * 100, cons_hits, cons_hits / 74 * 100))
A("| └ CITY_市本级 | 9/74 = 12.162% | 9/74 = 12.162%（不变） | 9/74 = 12.162%（不变） |")
A("| └ PROVINCE_全省 | 4/74 = 5.405%% | **0/74 = 0.000%%** | %d/74 = %.3f%% |" % (len(keep), len(keep) / 74 * 100))
A("| 未覆盖 | 57 | **61** | %d |" % cons_uncovered)
A("| 五档合计 | 61 | **65** | %d |" % (74 - cons_hits))
A("| `CITY_市本级` 价差 | 893,181.55 | **893,181.55（不变）** | 893,181.55（不变） |")
A("| `PROVINCE_全省` 价差（撤前·已作废） | 124,785.20 | **0.00（现行）** | **%s** |" % cons_prov_s)
A("")
A("复算（撤前·已作废）：现全省层 `−5.61 + 1.06 + 125,747.05 − 957.30 = 124,785.20` ✓；四条全撤后为 `0.00`；"
  "保守口径只撤 A 级两条（圆钉 −5.61、标准砖 −957.30），剩 `1.06 + 125,747.05 = %s`。" % cons_prov_s)
A("")
A("**A 级 = 本页自带标题**（圆钉 p122 萍乡、标准砖 p87 九江）；**B1 = 段内续页**（电焊条 p76 距离 6 页、石屑 p77 距离 7 页）。")
A("按上一轮定的「B2 不进建议」规矩，B1 可进建议；但若用户只认标题级证据，就走保守口径。")
A("")
A("## 三、五档要加一档「归属不符」")
A("")
A("| 档 | 现值 | 严格变体 |")
A("|---|---|---|")
A("| 无市本级价 | 6 | 6 |")
A("| 别名缺失 | 2 | 2 |")
A("| 规格档不符 | 11 | 11 |")
A("| 单位跨量纲 | 4 | 4 |")
A("| 品目不同·未定性 | 38 | 38 |")
A("| **归属不符·非景德镇口径** | 0 | **4** |")
A("| 合计 | 61 | **65** |")
A("")
A("新档的定性：这 4 项不是「没价」，是**匹配到的信息价条目属于别的市**（萍乡 1、南昌 2、九江 1），"
  "对景德镇项目既不是市本级价、也不是全省价，只能记未覆盖。")
A("")
A("## 四、与「撤圆钉」预案的关系")
A("")
A("- `表05修正预案_圆钉.md`（撤前·已作废：12/74、`124,790.81`）**只撤 1 条**，本变体撤 4 条，两者不冲突：前者是用户可能先批的最小改动，后者是把归属一次性改对。")
A("- 定案结果是本变体「严格」：9/74、PROVINCE 0.00。中间态「先撤圆钉」（12/74、124,790.81）已作废，仅历史复算。")
A("")
A("## 五、不做什么")
A("")
A("- 不写库、不改 `price_scope`、不重出 CSV/JSON/界面。")
A("- 不拿 415.13 / 400 顶 407.77（那两条同族行已查实是宜春/吉抚等市价，不是全省价）。")
A("- B2 的 85 页 / 3,058 行不进任何数字。")
open(os.path.join(GATE, "表05_归属修正待批.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
print("严格：命中 %d，PROVINCE %s，未覆盖 %d" % (strict_hits, strict_prov, strict_uncovered))
print("保守：命中 %d，PROVINCE %s，未覆盖 %d，撤 %s" % (cons_hits, cons_prov, cons_uncovered, A_keys))
print("-> 表05_归属修正待批.md / .json")
