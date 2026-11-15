# -*- coding: utf-8 -*-
"""白改黑覆盖率：13 个项目 resource_version 的材料价，能否被 2021-06 信息价（VERIFIED 行）覆盖。
匹配：族(thesaurus) + 品目同一 + 单位相容 + 规格同档，城市优先景德镇、次「全省」；
不做跨市、不做 t↔m3 换算（不可换即不匹配）。
输出：out\\信息价\\_gate\\白改黑覆盖率_202106.json + 控制台摘要。
"""
import csv, json, os, sqlite3, sys
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")
WS = r"D:\dsh\计价软件"
sys.path.insert(0, os.path.join(WS, "tools", "info_price"))
import thesaurus as T

CSV = os.path.join(WS, "out", "信息价", "csv_2021", "2021-06.v10.csv")
PROJ = os.path.join(WS, "out", "projects", "real")

info = defaultdict(list)
with open(CSV, encoding="utf-8-sig") as f:
    for r in csv.DictReader(f):
        if r.get("单位状态") != "VERIFIED":
            continue
        fam = T.info_family_of(r["材料名称"], r["规格型号"], r["单位"])
        info[fam].append(r)
print("信息价 VERIFIED 行 %d，族 %d" % (sum(len(v) for v in info.values()), len(info)))

def best_match(name, spec, unit, city_pref=("景德镇", "全省")):
    fam = T.classify(name, spec, unit)["family"]
    cands = info.get(fam, [])
    if not cands:
        return None, "族无覆盖"
    ok = []
    for c in cands:
        if T.exclusive_conflict(name, c["材料名称"]):
            continue
        if not T.item_compatible(name, c["材料名称"], fam)[0]:
            continue
        if not T.units_compatible(unit, c["单位"]):
            continue
        if T.norm_unit(unit) != T.norm_unit(c["单位"]):
            continue                       # 收紧：单位必须完全相同（t≠kg，避免量纲错配）
        if T.lcs_ratio(name, c["材料名称"]) < 0.60:
            continue                       # 收紧：名称 LCS≥0.60，滤掉同族不同品目
        if not T.spec_compatible(name, spec, c["材料名称"], c["规格型号"])[0]:
            continue
        ok.append(c)
    if not ok:
        return None, "品目/单位/规格不符"
    for city in city_pref:
        pool = [c for c in ok if c["城市"] == city]
        if pool:
            c = max(pool, key=lambda x: T.lcs_ratio(name, x["材料名称"]))
            return c, "city=%s" % city
    return None, "无本省/全省价"

res = []
tot_rows = tot_hit = 0
dev = []
for dn in sorted(os.listdir(PROJ)):
    db = os.path.join(PROJ, dn, "project.db")
    if not os.path.exists(db) or not dn.startswith("白改黑-"):
        continue
    con = sqlite3.connect(db)
    try:
        rows = con.execute("""select name, ifnull(spec,''), ifnull(unit,''), ifnull(market_price,0), kind
                              from resource_version""").fetchall()
    except sqlite3.OperationalError:
        continue
    finally:
        con.close()
    mat = [r for r in rows if r[3] and float(r[3]) > 0]
    hit = 0
    miss_reasons = Counter()
    for name, spec, unit, mp, kind in mat:
        c, why = best_match(name, spec, unit)
        if c:
            hit += 1
            try:
                ip = float(c["价格"])
                if ip > 0:
                    dev.append((float(mp) - ip) / ip)
            except Exception:
                pass
        else:
            miss_reasons[why] += 1
    tot_rows += len(mat)
    tot_hit += hit
    res.append(dict(project=dn, material_rows=len(mat), matched=hit,
                    coverage=round(hit / len(mat), 4) if mat else 0.0,
                    miss=dict(miss_reasons)))
    print("%-16s 材料行 %4d  命中 %4d  覆盖率 %5.1f%%  未命中原因 %s"
          % (dn, len(mat), hit, 100.0 * hit / len(mat) if mat else 0, dict(miss_reasons)))

dev.sort()
def pct(p):
    return round(dev[int(len(dev) * p)], 4) if dev else None
summary = dict(total_material_rows=tot_rows, matched=tot_hit,
               coverage=round(tot_hit / tot_rows, 4) if tot_rows else 0.0,
               dev_n=len(dev), dev_median=pct(0.5), dev_p10=pct(0.1), dev_p90=pct(0.9),
               within_5pct=round(sum(1 for d in dev if abs(d) <= 0.05) / len(dev), 4) if dev else None,
               projects=res)
out = os.path.join(WS, "out", "信息价", "_gate", "白改黑覆盖率_202106.json")
os.makedirs(os.path.dirname(out), exist_ok=True)
json.dump(summary, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("\n合计：材料行 %d，命中 %d，覆盖率 %.1f%%" % (tot_rows, tot_hit, 100.0 * tot_hit / tot_rows))
print("偏差（项目价 vs 信息价）：n=%d 中位 %s P10 %s P90 %s，±5%%内占比 %s"
      % (summary["dev_n"], summary["dev_median"], summary["dev_p10"], summary["dev_p90"], summary["within_5pct"]))
print("->", out)
