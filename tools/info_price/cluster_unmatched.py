# -*- coding: utf-8 -*-
"""未命中聚类：把 2021-06_未归类*.csv 按族聚合，给出「族缺口 top20」与缺口类型
（缺别名 / 缺规格档 / 单位不同基 / 品目不符），作为 thesaurus 的直接输入。
用法：python cluster_unmatched.py [csv]
输出：out\\信息价\\_gate\\未命中_族缺口top20.md + .csv
"""
import csv, os, sys
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")
WS = r"D:\dsh\计价软件"
sys.path.insert(0, os.path.join(WS, "tools", "info_price"))
import thesaurus as T

OUT = os.path.join(WS, "out", "信息价", "_gate")
src = sys.argv[1] if len(sys.argv) > 1 else os.path.join(OUT, "2021-06_未归类1512.csv")
rows = list(csv.DictReader(open(src, encoding="utf-8-sig")))
print("未命中行 %d（%s）" % (len(rows), os.path.basename(src)))

# 族内信息价「存在的单位集合」（判断缺口类型要看全族，不看单个最接近项）
import sqlite3
DB = os.path.join(WS, "out", "信息价", "info_price.sqlite")
con = sqlite3.connect("file:" + DB + "?mode=ro", uri=True)
fam_units = defaultdict(set)
fam_names = defaultdict(list)
for nm, sp, un in con.execute("""select name,ifnull(spec,''),ifnull(unit,'') from info_price
                                 where price>0 and ifnull(match_suspect,0)=0
                                 and (unit_status is null or unit_status='VERIFIED')"""):
    f = T.info_family_of(nm, sp, un)
    fam_units[f].add(T.norm_unit(un))
    fam_names[f].append(nm)
con.close()

stat = defaultdict(Counter)
for r in rows:
    fam = r["family"] or "未归类"
    name, spec, unit = r["name"], r["spec"], r["unit"]
    near, nspec, nunit = r["nearest"], r["nearest_spec"], r["nearest_unit"]
    if not near:
        kind = "族无覆盖"
    elif T.norm_unit(unit) and T.norm_unit(unit) not in fam_units.get(fam, set()) and fam_units.get(fam):
        kind = "单位不同基"
    elif T.lcs_ratio_raw(name, near) < 0.60:
        kind = "名称缺别名"
    elif not T.spec_compatible(name, spec, near, nspec)[0]:
        kind = "规格档缺"
    elif not T.item_compatible(name, near, fam)[0]:
        kind = "品目不符"
    else:
        kind = "其他"
    stat[fam]["miss"] += 1
    stat[fam][kind] += 1

order = sorted(stat, key=lambda f: -stat[f]["miss"])
lines = ["# 未命中族缺口 top20（2021-06，判据 v3）", "",
         "来源：`%s`（%d 行）。缺口类型判定：族无覆盖 > 单位不同基 > 名称缺别名 > 规格档缺 > 品目不符。" % (os.path.basename(src), len(rows)), "",
         "| # | 族 | 未命中 | 族无覆盖 | 名称缺别名 | 规格档缺 | 单位不同基 | 品目不符 | 其他 |",
         "|---|---|---|---|---|---|---|---|---|"]
for i, fam in enumerate(order[:20], 1):
    c = stat[fam]
    lines.append("| %d | %s | %d | %d | %d | %d | %d | %d | %d |"
                 % (i, fam, c["miss"], c["族无覆盖"], c["名称缺别名"], c["规格档缺"],
                    c["单位不同基"], c["品目不符"], c["其他"]))
lines += ["", "## 词表动作建议（按缺口类型）",
          "- **族无覆盖**：新增族（例：安装成品/工艺件/管件/机械台班不在材料族）——最高优先，一次补一族能吃掉一批；",
          "- **名称缺别名**：把该族未命中名与最接近信息价名做「别名对」，每条附 20 条样本；",
          "- **规格档缺**：信息价无该档（如 30# vs 60~100#），只能标 level=3，不新增别名；",
          "- **单位不同基**：t↔kg / m3↔t 需密度或换算表，否则不匹配（不得强配）。"]
p = os.path.join(OUT, "未命中_族缺口top20.md")
open(p, "w", encoding="utf-8").write("\n".join(lines) + "\n")
with open(os.path.join(OUT, "未命中_族缺口top20.csv"), "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["family", "miss", "no_family", "alias_gap", "spec_gap", "unit_gap", "item_mismatch", "other"])
    for fam in order:
        c = stat[fam]
        w.writerow([fam, c["miss"], c["族无覆盖"], c["名称缺别名"], c["规格档缺"],
                    c["单位不同基"], c["品目不符"], c["其他"]])
print("\n".join(lines[:14]))
print("->", p)
