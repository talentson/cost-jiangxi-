# -*- coding: utf-8 -*-
"""13 路覆盖率口径分解：city_hit 379→456（+77）与 province_hit 471→431（−40）各由什么引起。

做法：对 13 路每一条材料行，同时算「市本级候选」与「省价候选」，并逐行记录
  ① 候选是否存在  ② 是否过短名判据  ③ 是否有 source_id+page 出处
再按三档规则集汇总，得到两路计数，从而把差额归因到具体规则。

档位：
  R1 = 只按城市口径词表（CITY_市本级 / PROVINCE_全省），不设出处与短名要求
  R2 = R1 + 必须有 id 与 page（出处）
  R3 = R2 + 短名判据（= 现行 v3 最终口径）

输出：
  out\\信息价\\_gate\\覆盖率v3_逐行分解.csv
  out\\信息价\\_gate\\白改黑覆盖率_v3_三栏.json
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
GATE = os.path.join(WS, "out", "信息价", "_gate")
SCOPE_CITY, SCOPE_PROV = "CITY_市本级", "PROVINCE_全省"
CITY_NAME = "景德镇"      # 13 路工程所在市；CITY 桶只认本市价（TQ-13）


con = sqlite3.connect("file:" + DB + "?mode=ro", uri=True)
scopes = dict(con.execute("select price_scope, count(*) from info_price where issue='2021-06' "
                          "and unit_status='VERIFIED' and price>0 group by 1").fetchall())
print("2021-06 VERIFIED+有价 的 scope 分布：", scopes)
print("旧词表 CITY_景德镇 命中行数 =", con.execute(
    "select count(*) from info_price where price_scope='CITY_景德镇'").fetchone()[0])

info = defaultdict(list)
for rid, nm, sp, un, city, price, scope_, page in con.execute(
        """select id,name,ifnull(spec,''),ifnull(unit,''),city,price,price_scope,page
           from info_price where issue='2021-06' and unit_status='VERIFIED' and price>0"""):
    info[T.info_family_of(nm, sp, un)].append(
        dict(id=rid, name=nm, spec=sp, unit=un, city=city, price=price, scope=scope_, page=page))
con.close()

CLOSED = {"自来水", "水费", "施工用水", "生活用水", "水", "电", "电费", "民用电",
          "工业用电", "天然气", "煤气"}
DIM = {"水": {"m3"}, "自来水": {"m3"}, "施工用水": {"m3"}, "生活用水": {"m3"}, "水费": {"m3"},
       "电": {"kwh"}, "电费": {"kwh"}, "民用电": {"kwh"}, "工业用电": {"kwh"},
       "天然气": {"m3"}, "煤气": {"m3"}}
SPEC = re.compile(r"^\s*(?:[A-Za-z]|[0-9]|[#Φφϕ⌀Ø×xX*(（.·\-])")


def short_ok(name, unit, c):
    info_name = (c["name"] or "").strip()
    if len(info_name) > 2:
        return True, ""
    nm = (name or "").strip()
    if nm == info_name:
        return True, "同词"
    u = T.norm_unit(unit)
    if nm in CLOSED and info_name in DIM and u in DIM.get(nm, set()):
        return True, "封闭词表"
    if nm.startswith(info_name) and SPEC.match(nm[len(info_name):] or ""):
        return True, "带规格"
    return False, "短名假匹配"


def match(name, spec, unit, scope):
    fam = T.classify(name, spec, unit)["family"]
    best = None
    for c in info.get(fam, []):
        if c["scope"] != scope:
            continue
        # TQ-13：市本级桶只认本市价
        if scope == SCOPE_CITY and (c["city"] or "").strip() != CITY_NAME:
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
        best = c
        break
    return best


rows_out = []
cnt = Counter()
for dn in sorted(os.listdir(PROJ)):
    db = os.path.join(PROJ, dn, "project.db")
    if not os.path.exists(db) or not dn.startswith("白改黑-"):
        continue
    cn = sqlite3.connect(db)
    try:
        mats = cn.execute("""select name, ifnull(spec,''), ifnull(unit,''), ifnull(market_price,0)
                             from resource_version""").fetchall()
    except sqlite3.OperationalError:
        continue
    finally:
        cn.close()
    mats = [m for m in mats if m[3] and float(m[3]) > 0]
    for name, spec, unit, mp in mats:
        c_city = match(name, spec, unit, SCOPE_CITY)
        c_prov = None if c_city else match(name, spec, unit, SCOPE_PROV)
        for scope, c in (("CITY", c_city), ("PROV", c_prov)):
            if not c:
                continue
            ok, why = short_ok(name, unit, c)
            has_src = bool(c["id"]) and bool(c["page"])
            cnt[(scope, "R1")] += 1
            if has_src:
                cnt[(scope, "R2")] += 1
                if ok:
                    cnt[(scope, "R3")] += 1
            rows_out.append(dict(project=dn, name=name, spec=spec, unit=unit, market_price=mp,
                                 hit_scope=scope, info_name=c["name"], info_price=c["price"],
                                 info_id=c["id"], page=c["page"],
                                 has_src=int(has_src), short_ok=int(ok), short_reason=why,
                                 keeps_R2=int(has_src), keeps_R3=int(has_src and ok)))
        if not c_city and not c_prov:
            rows_out.append(dict(project=dn, name=name, spec=spec, unit=unit, market_price=mp,
                                 hit_scope="MISS", info_name="", info_price="", info_id="",
                                 page="", has_src=0, short_ok=0, short_reason="", keeps_R2=0, keeps_R3=0))

tot = len({(r["project"], r["name"], r["unit"], r["market_price"]) for r in rows_out}) or 1
c1, p1 = cnt[("CITY", "R1")], cnt[("PROV", "R1")]
c2, p2 = cnt[("CITY", "R2")], cnt[("PROV", "R2")]
c3, p3 = cnt[("CITY", "R3")], cnt[("PROV", "R3")]

print("\n== 三档分解（材料行 %d） ==" % tot)
for tag, (cc, pp) in (("R1 只按城市词表", (c1, p1)), ("R2 +出处", (c2, p2)), ("R3 +短名判据", (c3, p3))):
    print("  %-16s 市 %3d ＋ 省 %3d = %3d / %d = %.2f%%"
          % (tag, cc, pp, cc + pp, tot, 100.0 * (cc + pp) / tot))
print("\n  市本级：R1 %d → R2 %d（出处筛掉 %d）→ R3 %d（短名筛掉 %d）" % (c1, c2, c1 - c2, c3, c2 - c3))
print("  省价  ：R1 %d → R2 %d（出处筛掉 %d）→ R3 %d（短名筛掉 %d）" % (p1, p2, p1 - p2, p3, p2 - p3))

v2 = json.load(open(os.path.join(GATE, "白改黑覆盖率_v2.json"), encoding="utf-8"))
print("\n== 与已发布 v2 对比 ==")
print("  v2 已发布   city %d / prov %d / any %.4f" % (v2["city_hit"], v2["province_hit"], v2["any_coverage"]))
print("  v3 R3       city %d / prov %d / any %.4f" % (c3, p3, (c3 + p3) / tot))
print("  差          city %+d / prov %+d" % (c3 - v2["city_hit"], p3 - v2["province_hit"]))

p = os.path.join(GATE, "覆盖率v3_逐行分解.csv")
with open(p, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows_out[0].keys()))
    w.writeheader()
    w.writerows(rows_out)

three = {
    "issue": "2021-06", "total_material_rows": tot,
    "v2_已发布": {"city_hit": v2["city_hit"], "province_hit": v2["province_hit"],
                  "any_coverage": v2["any_coverage"],
                  "口径": "旧城市词表（CITY_景德镇），该词表现值域内已 0 行；any=35.99%"},
    "v3_正确词表": {"city_hit": c1, "province_hit": p1, "any_coverage": round((c1 + p1) / tot, 4),
                    "口径": "CITY_市本级 + PROVINCE_全省，不设出处与短名要求（R1）"},
    "v3_正确词表_加出处与短名": {"city_hit": c3, "province_hit": p3,
                                "any_coverage": round((c3 + p3) / tot, 4),
                                "口径": "R3 = R1 + 必须有 id/page + 短名判据"},
    "分解": {
        "city": {"v2到R1": c1 - v2["city_hit"], "R1到R2": c2 - c1, "R2到R3": c3 - c2},
        "province": {"v2到R1": p1 - v2["province_hit"], "R1到R2": p2 - p1, "R2到R3": p3 - p2},
        "说明": "v2→R1 的变动来自城市口径词表（旧词表现值域 0 行）；R1→R2 是出处（id/page）筛选；R2→R3 是短名判据",
    },
    "可用覆盖": {"值": None, "状态": "作废待重算",
                "理由": "25.06% 的分子来自 v2 的 379/471，词表已错；within5/within20 需在新分子上重算"},
}
jp = os.path.join(GATE, "白改黑覆盖率_v3_三栏.json")
json.dump(three, open(jp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("\n-> %s\n-> %s" % (p, jp))
