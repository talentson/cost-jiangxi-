# -*- coding: utf-8 -*-
"""白改黑覆盖率 v2（带城市口径）：2021-06 信息价 × 13 个工程 resource_version。

口径（Chief 2026-11-11）：
  - price_scope：CITY_景德镇 / CITY_其他 / PROVINCE_全省（按信息价行的城市判定）
  - **A10 只用 CITY_景德镇**；PROVINCE_全省 只作「参考价差」另列并标「非分市价」
  - 匹配：族 + 品目同一 + 单位完全相同 + 名称 LCS≥0.60 + 规格同档；不跨市、不换算
  - 分族明细：命中/未命中 + ±5% / ±20% / >±50% 分布
输出：out\\信息价\\_gate\\白改黑覆盖率_v2.json + .md
"""
import csv, json, os, sqlite3, sys
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")
WS = r"D:\dsh\计价软件"
sys.path.insert(0, os.path.join(WS, "tools", "info_price"))
import thesaurus as T

DB = os.path.join(WS, "out", "信息价", "info_price.sqlite")
PROJ = os.path.join(WS, "out", "projects", "real")
OUT = os.path.join(WS, "out", "信息价", "_gate")

con = sqlite3.connect("file:" + DB + "?mode=ro", uri=True)
info = defaultdict(list)
for nm, sp, un, city, price, scope_, page in con.execute(
        """select name, ifnull(spec,''), ifnull(unit,''), city, price, price_scope, page
           from info_price where issue='2021-06' and unit_status='VERIFIED' and price>0"""):
    fam = T.info_family_of(nm, sp, un)
    info[fam].append(dict(name=nm, spec=sp, unit=un, city=city, price=price, scope=scope_, page=page))
con.close()
print("2021-06 VERIFIED 信息价行 %d，族 %d" % (sum(len(v) for v in info.values()), len(info)))


def match(name, spec, unit, want_scope):
    fam = T.classify(name, spec, unit)["family"]
    cands = [c for c in info.get(fam, []) if c["scope"] == want_scope]
    ok = []
    for c in cands:
        if T.exclusive_conflict(name, c["name"]):
            continue
        if not T.item_compatible(name, c["name"], fam)[0]:
            continue
        if T.norm_unit(unit) != T.norm_unit(c["unit"]):
            continue
        if T.lcs_ratio_raw(name, c["name"]) < 0.60:
            continue
        if not T.spec_compatible(name, spec, c["name"], c["spec"])[0]:
            continue
        ok.append(c)
    if not ok:
        return None, fam
    return max(ok, key=lambda x: T.lcs_ratio_raw(name, x["name"])), fam


projects, fam_stat = [], defaultdict(lambda: Counter())
tot = tot_city = tot_prov = 0
dev_city, dev_prov = [], []
unmatched_rows = []
for dn in sorted(os.listdir(PROJ)):
    db = os.path.join(PROJ, dn, "project.db")
    if not os.path.exists(db) or not dn.startswith("白改黑-"):
        continue
    cn = sqlite3.connect(db)
    try:
        rows = cn.execute("""select name, ifnull(spec,''), ifnull(unit,''), ifnull(market_price,0)
                             from resource_version""").fetchall()
    except sqlite3.OperationalError:
        continue
    finally:
        cn.close()
    mat = [r for r in rows if r[3] and float(r[3]) > 0]
    ncity = nprov = 0
    for name, spec, unit, mp in mat:
        c, fam = match(name, spec, unit, "CITY_景德镇")
        if c:
            ncity += 1
            fam_stat[fam]["city_hit"] += 1
            if c["price"]:
                d = (float(mp) - c["price"]) / c["price"]
                dev_city.append(d)
                fam_stat[fam]["city_n"] += 1
                if abs(d) <= 0.05: fam_stat[fam]["city_5"] += 1
                if abs(d) <= 0.20: fam_stat[fam]["city_20"] += 1
                if abs(d) > 0.50: fam_stat[fam]["city_50p"] += 1
            continue
        c2, fam2 = match(name, spec, unit, "PROVINCE_全省")
        if c2:
            nprov += 1
            fam_stat[fam2]["prov_hit"] += 1
            if c2["price"]:
                d = (float(mp) - c2["price"]) / c2["price"]
                dev_prov.append(d)
                fam_stat[fam2]["prov_n"] += 1
        else:
            fam_stat[fam]["miss"] += 1
            # 未命中清单：族 + 最接近的信息价名称 + LCS（供下一轮 thesaurus 用）
            pool = info.get(fam, [])
            best = max(pool, key=lambda x: T.lcs_ratio_raw(name, x["name"])) if pool else None
            unmatched_rows.append(dict(project=dn, name=name, spec=spec, unit=unit,
                                       market_price=mp, family=fam,
                                       nearest=(best["name"] if best else ""),
                                       nearest_spec=(best["spec"] if best else ""),
                                       nearest_unit=(best["unit"] if best else ""),
                                       lcs=(round(T.lcs_ratio_raw(name, best["name"]), 3) if best else 0.0)))
    projects.append(dict(project=dn, material_rows=len(mat), city_hit=ncity, province_hit=nprov,
                         miss=len(mat) - ncity - nprov,
                         city_cov=round(ncity / len(mat), 4) if mat else 0.0,
                         any_cov=round((ncity + nprov) / len(mat), 4) if mat else 0.0))
    tot += len(mat); tot_city += ncity; tot_prov += nprov
    print("%-16s 材料 %4d | 景德镇价 %4d (%.1f%%) | 全省价 %4d | 未命中 %4d"
          % (dn, len(mat), ncity, 100.0 * ncity / len(mat) if mat else 0, nprov,
             len(mat) - ncity - nprov))


def dist(v):
    if not v:
        return dict(n=0)
    s = sorted(v)
    def q(p):
        return round(s[min(len(s) - 1, int(len(s) * p))], 4)
    return dict(n=len(v), median=q(0.5), p10=q(0.1), p90=q(0.9),
                within5=round(sum(1 for x in v if abs(x) <= 0.05) / len(v), 4),
                within20=round(sum(1 for x in v if abs(x) <= 0.20) / len(v), 4),
                over50=round(sum(1 for x in v if abs(x) > 0.50) / len(v), 4))

fams = []
for fam, c in sorted(fam_stat.items(), key=lambda kv: -(kv[1]["city_hit"] + kv[1]["prov_hit"])):
    fams.append(dict(family=fam, city_hit=c["city_hit"], province_hit=c["prov_hit"], miss=c["miss"],
                     city_within5=round(c["city_5"] / c["city_n"], 4) if c["city_n"] else None,
                     city_within20=round(c["city_20"] / c["city_n"], 4) if c["city_n"] else None,
                     city_over50=round(c["city_50p"] / c["city_n"], 4) if c["city_n"] else None))
summary = dict(issue="2021-06", total_material_rows=tot,
               city_hit=tot_city, province_hit=tot_prov,
               city_coverage=round(tot_city / tot, 4) if tot else 0,
               any_coverage=round((tot_city + tot_prov) / tot, 4) if tot else 0,
               dev_city=dist(dev_city), dev_province=dist(dev_prov),
               projects=projects, families=fams)
os.makedirs(OUT, exist_ok=True)
jp = os.path.join(OUT, "白改黑覆盖率_v2.json")
json.dump(summary, open(jp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
# 未命中清单（Chief 第 4 条：给 thesaurus 的直接输入）
import csv as _csv
up = os.path.join(OUT, "2021-06_未归类%d.csv" % len(unmatched_rows))
with open(up, "w", encoding="utf-8-sig", newline="") as fh:
    w = _csv.DictWriter(fh, fieldnames=list(unmatched_rows[0].keys()) if unmatched_rows else ["project"])
    w.writeheader()
    w.writerows(unmatched_rows)
print("\n未命中清单 %d 行 -> %s" % (len(unmatched_rows), up))
print("\n合计材料行 %d：景德镇分市价命中 %d（%.1f%%）、全省价 %d、未命中 %d"
      % (tot, tot_city, 100.0 * tot_city / tot, tot_prov, tot - tot_city - tot_prov))
print("偏差（仅景德镇价，A10 可用）：", dist(dev_city))
print("参考价差（全省价，非分市价，不入 A10）：", dist(dev_prov))
print("\n分族（前 12）：")
for f in fams[:12]:
    print("  %-10s 市价命中 %3d 全省 %3d 未命中 %3d | ±5%% %s ±20%% %s >±50%% %s"
          % (f["family"], f["city_hit"], f["province_hit"], f["miss"],
             f["city_within5"], f["city_within20"], f["city_over50"]))
print("\n->", jp)

