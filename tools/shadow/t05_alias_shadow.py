# -*- coding: utf-8 -*-
"""表-05 别名能力「旁路试接」——**不改主线**，只算“若接了 thesaurus 会怎样”。

背景（Chief 2026-11-14）：别名词表 `tools/info_price/thesaurus.py` 只被覆盖率侧引用，
表-05 匹配器 `tools/engine/info_price.py` 没接。结果 `非泵送预拌混凝土 C15`（表-05 名）
对不上库里的 `非泵送砼`（spec=C15普通碎石砼）→ 48 行判「无同期信息价」，
而覆盖率侧因别名命中。

本脚本只读产物 + 只读库，算出四件事，供决定“接不接”：
  ① 新增命中多少行（按族 + 强度档 + 单位闸）；
  ② 其中进「可算」多少、进「待核实」多少（沿用主线的 +RATIO_LIMIT 口径闸）；
  ③ 金额变化多少（分 CITY / PROVINCE，不合并）；
  ④ **误配检查**：把 SMA / AC 这类沥青混凝土是否被一起放进来单独列出。

产物：out\\shadow\\t05_alias\\影子结果.json/.md（不与正式产物同目录）。
用法：python tools\\shadow\\t05_alias_shadow.py [--issue 2021-06] [--city 景德镇]
退出码：0 = 跑完（这是分析，不是门禁）。
"""
import argparse
import glob
import io
import json
import os
import re
import sqlite3
import sys
from decimal import Decimal as D

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(WS, "tools", "engine"))
sys.path.insert(0, os.path.join(WS, "tools", "info_price"))
sys.path.insert(0, os.path.join(WS, "tools", "reports"))
import gen_material_diff as G   # noqa: E402
import info_price as IP         # noqa: E402
import thesaurus as T           # noqa: E402

GRADE_RE = re.compile(r"C\s*(\d{2})")


def family_of_text(text):
    """按别名表找族：返回族 dict 或 None。"""
    t = T.normalize(text or "")
    for fam in T.FAMILIES:
        if not fam.get("matchable"):
            continue
        for a in [fam.get("canon", "")] + list(fam.get("aliases") or []):
            na = T.normalize(a)
            if na and na in t:
                return fam
    return None


def grade_of(text):
    m = GRADE_RE.search((text or "").replace(" ", ""))
    return ("C%s" % m.group(1)) if m else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--issue", default="2021-06")
    ap.add_argument("--city", default="景德镇")
    ap.add_argument("--outdir", default=os.path.join(WS, "out", "shadow", "t05_alias"))
    a = ap.parse_args()

    con = sqlite3.connect(os.path.join(WS, "out", "信息价", "info_price.sqlite"))
    con.row_factory = sqlite3.Row
    rows = [dict(r) for r in con.execute(
        "select id,name,spec,unit,price,city,price_scope,usable from info_price"
        " where issue=? and price is not null and price>0"
        "   and (usable is null or usable=1)", (a.issue,))]
    con.close()

    city_rows = [r for r in rows if r.get("price_scope") == "CITY_市本级" and r.get("city") == a.city]
    prov_rows = [r for r in rows if r.get("price_scope") == "PROVINCE_全省"]

    def find_alias_hit(name, spec, unit):
        """族 + 强度档 + 单位闸；先本市后市省，返回 (row, scope) 或 None。"""
        fam = family_of_text("%s %s" % (name or "", spec or ""))
        if not fam:
            return None
        if T.norm_unit(unit) not in [T.norm_unit(u) for u in (fam.get("units") or [])]:
            return None
        grade = grade_of("%s %s" % (name or "", spec or ""))
        if fam.get("spec_kind") == "strength" and not grade:
            return None
        for pool, sc in ((city_rows, "CITY_市本级"), (prov_rows, "PROVINCE_全省")):
            for r in pool:
                rf = family_of_text("%s %s" % (r.get("name") or "", r.get("spec") or ""))
                if not rf or rf.get("family") != fam.get("family"):
                    continue
                if fam.get("spec_kind") == "strength":
                    if grade_of("%s %s" % (r.get("name") or "", r.get("spec") or "")) != grade:
                        continue
                if T.norm_unit(r.get("unit")) != T.norm_unit(unit):
                    continue
                return r, sc
        return None

    books = [p for p in sorted(glob.glob(os.path.join(
        WS, "out", "projects", "real", "白改黑-*", "out",
        "表-05_主要材料及价差_*.json")))
        if not any(k in os.path.basename(p) for k in ("验证", "待批"))]

    hits = []
    for p in books:
        d = json.load(io.open(p, encoding="utf-8"))
        for r in d.get("行") or []:
            if str(r.get("status")) != G.NO_PI:
                continue
            got = find_alias_hit(r.get("name"), r.get("spec"), r.get("unit"))
            if not got:
                continue
            hit, sc = got
            qty = D(str(r.get("qty") or "0"))
            bp = D(str(r.get("budget_price") or "0"))
            price = D(str(hit["price"]))
            # 除税（表-05 口径）：信息价含税 → ÷(1+税率)
            rate = IP.tax_rate(hit.get("tax")) if hit.get("tax") else None
            ex = price / (D(1) + D(str(rate))) if rate else price
            ratio = None
            if bp > 0:
                ratio = float(ex / bp if ex > bp else bp / ex)
            pending = bool(ratio and ratio > float(G.RATIO_LIMIT))
            amt = (ex - bp) * qty
            hits.append({"工程": d["工程"].replace("白改黑-", ""), "材料": r.get("name"),
                         "规格": r.get("spec"), "单位": r.get("unit"), "qty": str(qty),
                         "预算价": str(bp), "信息价含税": str(price), "税率": hit.get("tax"),
                         "除税价": str(ex.quantize(D("0.01"))),
                         "倍数": round(ratio, 2) if ratio else None,
                         "预测落点": "待核实（超倍数闸）" if pending else "可算",
                         "价差": str(amt.quantize(D("0.01"))), "口径": sc,
                         "源行": "id=%s p%s seq=%s %s" % (hit.get("id"), hit.get("page"),
                                                          hit.get("seq"), hit.get("city"))})

    os.makedirs(a.outdir, exist_ok=True)
    with open(os.path.join(a.outdir, "影子结果.json"), "w", encoding="utf-8") as fh:
        json.dump(hits, fh, ensure_ascii=False, indent=1)

    n_calc = [h for h in hits if h["预测落点"] == "可算"]
    n_pend = [h for h in hits if h["预测落点"] != "可算"]
    amt_city = sum(D(h["价差"]) for h in n_calc if h["口径"].startswith("CITY"))
    amt_prov = sum(D(h["价差"]) for h in n_calc if h["口径"].startswith("PROVINCE"))
    # 误配检查：沥青混凝土族（SMA/AC）是否被放进来
    asph = [h for h in hits if "沥青" in (h["材料"] or "")]

    print("== 表-05 别名旁路试接（期 %s / %s，只读，不写正式产物）==" % (a.issue, a.city))
    print("若接 thesaurus：新增命中 **%d 行** → 可算 %d ｜ 待核实 %d"
          % (len(hits), len(n_calc), len(n_pend)))
    print("金额变化（仅可算行，分口径不相加）：CITY %s ｜ PROVINCE %s"
          % (amt_city.quantize(D("0.01")), amt_prov.quantize(D("0.01"))))
    print("\n%-14s %-22s %-6s %-8s %-10s %-8s %s"
          % ("工程", "材料", "qty", "除税价", "倍数", "落点", "口径"))
    for h in hits[:20]:
        print("%-14s %-22s %-6s %-8s %-10s %-8s %s"
              % (h["工程"], (h["材料"] or "")[:22], h["qty"], h["除税价"],
                 h["倍数"], h["预测落点"], h["口径"]))
    print("\n误配检查（沥青族）：%d 行 %s"
          % (len(asph), [(x["材料"], x["倍数"]) for x in asph[:6]]))
    print("OUT=%s" % a.outdir)
    print("ALIAS_SHADOW=DONE 新增=%d 可算=%d 待核实=%d" % (len(hits), len(n_calc), len(n_pend)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
