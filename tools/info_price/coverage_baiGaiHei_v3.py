# -*- coding: utf-8 -*-
"""白改黑覆盖率 v3：在 v2 口径上加两条 Chief 2026-11-13 硬约束，**新旧并列**。

新增约束（只影响判定，不改 v2 产物）：
  C1 短名不得子串匹配：`info_name` 长度 ≤2 时，仅当
     (a) 池名称与该 info_name 完全相同，或
     (b) 该 info_name 属公用事业价（电/水）且单位归一后相同，或
     (c) 命中带 page 且名称在池侧是独立词/前缀带规格（可复核）
     才允许算命中；否则判「短名假匹配」，从分子剔除。
  C2 每条命中必须有出处：`source_id`（info_price.id）与 `source_line`（期次|p页码）缺一不算命中。

输出：
  out\\信息价\\_gate\\白改黑覆盖率_v3_短名剔除.json（含 旧/新 两套数 + 逐工程对照）
  out\\信息价\\_gate\\白改黑覆盖率_v3_短名剔除.csv（逐工程）
**不覆盖 v2**：v2 的 any_coverage/可用覆盖仍是现行对外口径，v3 只作修正对照。
"""
import csv
import json
import os
import re
import sqlite3
import sys
from collections import Counter, defaultdict

sys.stdout.reconfigure(encoding="utf-8")
WS = r"D:\dsh\计价软件"
sys.path.insert(0, os.path.join(WS, "tools", "info_price"))
import thesaurus as T

DB = os.path.join(WS, "out", "信息价", "info_price.sqlite")
PROJ = os.path.join(WS, "out", "projects", "real")
OUT = os.path.join(WS, "out", "信息价", "_gate")
V2 = os.path.join(OUT, "白改黑覆盖率_v2.json")

con = sqlite3.connect("file:" + DB + "?mode=ro", uri=True)
info = defaultdict(list)
for rid, nm, sp, un, city, price, scope_, page in con.execute(
        """select id, name, ifnull(spec,''), ifnull(unit,''), city, price, price_scope, page
           from info_price where issue='2021-06' and unit_status='VERIFIED' and price>0 and ifnull(usable,1)=1 and ifnull(price_scope,'')<>'UNKNOWN'"""):
    fam = T.info_family_of(nm, sp, un)
    info[fam].append(dict(id=rid, name=nm, spec=sp, unit=un, city=city,
                          price=price, scope=scope_, page=page))
con.close()
print("2021-06 VERIFIED 信息价行 %d，族 %d" % (sum(len(v) for v in info.values()), len(info)))

UTIL = {"电": {"kwh", "度", "kw·h", "千瓦时"}, "水": {"m3", "吨", "t"}}


def _tokens(s):
    return [t for t in re.split(r"[\s,，、;；:：()（）\[\]/×xX*]+", s or "") if t]


def short_ok(name, unit, c):
    """C1：短名命中的合法性。返回 (ok, 理由)。"""
    info_name = (c["name"] or "").strip()
    if len(info_name) > 2:
        return True, ""
    if (name or "").strip() == info_name:
        return True, "同词命中"
    nu = T.norm_unit(unit)
    if info_name in UTIL and nu in UTIL[info_name] and (name or "").strip().endswith(info_name):
        return True, "公用事业·单位同量纲"
    u = (unit or "").strip()
    if u and info_name in _tokens(name or ""):
        return True, "带规格·词边界"
    if re.match(r"^" + re.escape(info_name) + r"(?:\s*[A-Za-z0-9]*[#Φφ×xX*(（.·\-]|\s*[A-Za-z0-9])", name or "") and len(name or "") > len(info_name):
        return True, "带规格·前缀"
    return False, "短名假匹配"


CITY_NAME = "景德镇"      # 13 路工程所在市；CITY 桶只认本市价（TQ-13）


def match(name, spec, unit, want_scope):
    fam = T.classify(name, spec, unit)["family"]
    ok = []
    for c in info.get(fam, []):
        if c["scope"] != want_scope:
            continue
        # TQ-13：市本级桶只认本市价；外市价不得当本市（碎石 南昌 75 vs 景德镇 150）
        if want_scope == "CITY_市本级" and (c["city"] or "").strip() != CITY_NAME:
            continue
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


projects, drop_rows = [], []
tot = tot_city = tot_prov = 0
new_tot = new_city = new_prov = 0
short_hits = 0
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
    oc = op = nc = npr = 0
    for name, spec, unit, mp in mat:
        for scope_, old_ctr in (("CITY_市本级", "city"), ("PROVINCE_全省", "prov")):
            c, fam = match(name, spec, unit, scope_)
            if not c:
                continue
            if scope_ == "CITY_市本级":
                oc += 1
            else:
                op += 1
            ok, why = short_ok(name, unit, c)
            has_src = bool(c["id"]) and bool(c["page"])
            keep = ok and has_src
            if len((c["name"] or "").strip()) <= 2:
                short_hits += 1
            if keep:
                if scope_ == "CITY_市本级":
                    nc += 1
                else:
                    npr += 1
            else:
                drop_rows.append(dict(project=dn, name=name, spec=spec, unit=unit,
                                      market_price=mp, scope=scope_, info_name=c["name"],
                                      info_price=c["price"], info_id=c["id"], page=c["page"],
                                      reason=why if not ok else "缺 source_id/page"))
            break
    projects.append(dict(project=dn, material_rows=len(mat),
                         旧_city_hit=oc, 旧_province_hit=op,
                         旧_any_cov=round((oc + op) / len(mat), 4) if mat else 0.0,
                         新_city_hit=nc, 新_province_hit=npr,
                         新_any_cov=round((nc + npr) / len(mat), 4) if mat else 0.0))
    tot += len(mat)
    tot_city += oc
    tot_prov += op
    new_tot += len(mat)
    new_city += nc
    new_prov += npr
    print("%-16s 材料 %4d | 旧 市%4d 省%4d (%.1f%%) | 新 市%4d 省%4d (%.1f%%) | 剔除 %d"
          % (dn, len(mat), oc, op, 100.0 * (oc + op) / len(mat) if mat else 0,
             nc, npr, 100.0 * (nc + npr) / len(mat) if mat else 0, (oc + op) - (nc + npr)))

v2 = json.load(open(V2, encoding="utf-8"))
old_any = (tot_city + tot_prov) / tot
new_any = (new_city + new_prov) / tot
summary = {
    "issue": "2021-06",
    "口径": "v3 = v2 判据 + 短名判据 + 必须有 source_id/page + 过滤 usable=0 与 price_scope=UNKNOWN；新旧并列，不覆盖 v2",
    "total_material_rows": tot,
    "旧": {"city_hit": tot_city, "province_hit": tot_prov,
           "any_coverage": round(old_any, 4),
           "与v2一致": abs(old_any - v2["any_coverage"]) <= 0.0005,
           "v2_any_coverage": v2["any_coverage"]},
    "新": {"city_hit": new_city, "province_hit": new_prov,
           "any_coverage": round(new_any, 4)},
    "剔除合计": (tot_city + tot_prov) - (new_city + new_prov),
    "短名命中(旧口径内)": short_hits,
    "projects": projects,
}
p = os.path.join(OUT, "白改黑覆盖率_v3_短名剔除.json")
json.dump(summary, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

cp = os.path.join(OUT, "白改黑覆盖率_v3_短名剔除.csv")
with open(cp, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(projects[0].keys()))
    w.writeheader()
    w.writerows(projects)

dp = os.path.join(OUT, "覆盖率_v3_剔除明细.csv")
with open(dp, "w", encoding="utf-8-sig", newline="") as f:
    fields = ["project", "name", "spec", "unit", "market_price", "scope",
              "info_name", "info_price", "info_id", "page", "reason"]
    w = csv.DictWriter(f, fieldnames=fields)
    w.writeheader()
    w.writerows(drop_rows)

print("\n== 13 路合计（新旧并列） ==")
print("  旧：市 %d + 省 %d = %d / %d = %.2f%%（v2 报 %.2f%%，一致=%s）"
      % (tot_city, tot_prov, tot_city + tot_prov, tot, 100 * old_any,
         100 * v2["any_coverage"], abs(old_any - v2["any_coverage"]) <= 0.0005))
print("  新：市 %d + 省 %d = %d / %d = %.2f%%"
      % (new_city, new_prov, new_city + new_prov, tot, 100 * new_any))
print("  短名命中（旧口径内）%d 行；剔除合计 %d 行" % (short_hits, len(drop_rows)))
print("-> %s\n-> %s\n-> %s" % (p, cp, dp))
