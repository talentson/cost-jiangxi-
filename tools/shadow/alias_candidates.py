# -*- coding: utf-8 -*-
"""别名表候选生成（**只出清单，不落别名表**，Chief 2026-11-14 定）。

定位：`thesaurus.py` 是**族判据**（33 别名、spec_kind），不能直接接进 `info_price.py`；
它只当候选生成器，逐条转成 `out\\信息价\\别名表.json` 的条目，每条必须带
`basis`（同物异名依据）与 `evidence`（期次＋页＋序＋价格＋info_id）。

候选条件（全部满足才进清单）：
  ① 表-05 名与库名属同一族（thesaurus FAMILIES）；
  ② 单位相同（`thesaurus.norm_unit`）；
  ③ 族 `spec_kind='strength'` 时强度等级必须同档（C15 只配 C15）；
  ④ 库行 `usable≠0`、`price>0`，口径限 CITY_市本级(工程城市) 与 PROVINCE_全省；
  ⑤ 倍数一并列出：>3 倍标「先判口径」，供人工否决。

产物：`out\\shadow\\alias\\候选_别名表.csv` ＋ 同名 `.md`（分族计数）。
用法：python tools\\shadow\\alias_candidates.py [--issue 2021-06] [--city 景德镇]
"""
import argparse
import csv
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
import info_price as IP   # noqa: E402
import thesaurus as T     # noqa: E402
import gen_material_diff as G  # noqa: E402

GRADE_RE = re.compile(r"C\s*(\d{2})")


def fam_of(text):
    """族判定用**最长别名匹配**，不用「任意别名出现在串里」。

    实测教训：`ARF水泥基渗透结晶型防水涂料` 含有「水泥」，按子串会归进水泥族，
    于是 `水泥 32.5` 被配上 18.58 元/桶的防水涂料（71 倍）。最长匹配会把它归到涂料族。
    """
    t = T.normalize(text or "")
    best = None
    for fam in T.FAMILIES:
        if not fam.get("matchable"):
            continue
        for a in [fam.get("canon", "")] + list(fam.get("aliases") or []):
            na = T.normalize(a)
            if na and na in t and (best is None or len(na) > best[0]):
                best = (len(na), fam)
    return best[1] if best else None


def grade_of(text):
    m = GRADE_RE.search((text or "").replace(" ", ""))
    return ("C%s" % m.group(1)) if m else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--issue", default="2021-06")
    ap.add_argument("--city", default="景德镇")
    ap.add_argument("--outdir", default=os.path.join(WS, "out", "shadow", "alias"))
    a = ap.parse_args()

    con = sqlite3.connect(os.path.join(WS, "out", "信息价", "info_price.sqlite"))
    con.row_factory = sqlite3.Row
    pool = [dict(r) for r in con.execute(
        "select id,name,spec,unit,price,tax,city,price_scope,page,seq,usable"
        " from info_price where issue=? and price is not null and price>0"
        "   and (usable is null or usable=1)", (a.issue,))]
    con.close()

    books = [p for p in sorted(glob.glob(os.path.join(
        WS, "out", "projects", "real", "白改黑-*", "out",
        "表-05_主要材料及价差_*.json")))
        if not any(k in os.path.basename(p) for k in ("验证", "待批"))]

    seen = {}
    for p in books:
        d = json.load(io.open(p, encoding="utf-8"))
        for r in d.get("行") or []:
            if str(r.get("status")) not in (G.NO_PI, G.SPEC_TIER_MISMATCH,
                                            getattr(G, "TIER_INCOMPARABLE", "")):
                continue
            key = (r.get("name"), r.get("spec"), r.get("unit"))
            if key in seen:
                seen[key]["工程数"] += 1
                continue
            seen[key] = {"工程数": 1, "行": r, "工程": d["工程"].replace("白改黑-", "")}

    cands = []
    for key, info in seen.items():
        r = info["行"]
        name, spec, unit = r.get("name"), r.get("spec") or "", r.get("unit") or ""
        fam = fam_of("%s %s" % (name, spec))
        if not fam:
            continue
        grade = grade_of("%s %s" % (name, spec))
        if fam.get("spec_kind") == "strength" and not grade:
            continue
        best = None
        for row in pool:
            rf = fam_of("%s %s" % (row.get("name") or "", row.get("spec") or ""))
            if not rf or rf.get("family") != fam.get("family"):
                continue
            if T.norm_unit(row.get("unit")) != T.norm_unit(unit):
                continue
            if fam.get("spec_kind") == "strength":
                if grade_of("%s %s" % (row.get("name") or "", row.get("spec") or "")) != grade:
                    continue
            ps = str(row.get("price_scope") or "")
            if ps.startswith("CITY") and row.get("city") != a.city:
                continue
            if ps not in ("CITY_市本级", "PROVINCE_全省"):
                continue
            rank = 0 if ps.startswith("CITY") else 1
            if best is None or rank < best[0]:
                best = (rank, row)
        if not best:
            continue
        row = best[1]
        bp = D(str(r.get("budget_price") or "0"))
        incl = D(str(row["price"]))
        rate = IP.tax_rate(row.get("tax")) if row.get("tax") else None
        ex = incl / (D(1) + D(str(rate))) if rate else incl
        ratio = None
        if bp > 0:
            ratio = float(ex / bp if ex > bp else bp / ex)
        cands.append({
            "表05名": name, "表05规格": spec, "单位": unit,
            "库内名": row.get("name"), "库内规格": row.get("spec") or "",
            "info_id": row.get("id"), "期次": a.issue,
            "页": row.get("page"), "序": row.get("seq"),
            "口径": row.get("price_scope"), "城市": row.get("city"),
            "含税价": str(incl), "税率": row.get("tax"),
            "除税价": str(ex.quantize(D("0.01"))), "预算价": str(bp),
            "倍数": round(ratio, 2) if ratio else "",
            "族": fam.get("family"), "spec_kind": fam.get("spec_kind"),
            "覆盖工程数": info["工程数"],
            "建议kind": ("strength" if fam.get("spec_kind") == "strength" else "alias"),
            "basis建议": ("同族同档同单位；表-05 名与信息价名为同物异名，强度等级一致"
                        if fam.get("spec_kind") == "strength" else
                        "同族同单位；名称结构差（规格在名尾/别名写法），需人工确认同物"),
            "evidence": "id=%s｜%s｜p%s seq=%s｜%s｜%s %s｜含税 %s"
                        % (row.get("id"), a.issue, row.get("page"), row.get("seq"),
                           row.get("city"), row.get("name"), row.get("spec") or "", incl),
            "风险": ("先判口径（倍数>3）" if (ratio and ratio > 3) else ""),
        })

    cands.sort(key=lambda x: (x["族"], -x["覆盖工程数"], x["表05名"]))
    os.makedirs(a.outdir, exist_ok=True)
    cp = os.path.join(a.outdir, "候选_别名表.csv")
    with open(cp, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(cands[0].keys()) if cands else ["表05名"])
        w.writeheader()
        w.writerows(cands)

    from collections import Counter
    byfam = Counter(c["族"] for c in cands)
    risky = [c for c in cands if c["风险"]]
    md = os.path.join(a.outdir, "候选_别名表.md")
    with open(md, "w", encoding="utf-8") as fh:
        fh.write("# 别名表候选（只出清单，未落别名表）\n\n")
        fh.write("- 期次 %s / %s；候选 **%d** 条（去重：表05名+规格+单位）\n" % (a.issue, a.city, len(cands)))
        fh.write("- 其中倍数>3 需先判口径：**%d** 条\n\n" % len(risky))
        fh.write("| 族 | 候选数 |\n|---|---:|\n")
        for k, v in byfam.most_common():
            fh.write("| %s | %d |\n" % (k, v))
        fh.write("\n| 表05名 | 库内名 | 库内规格 | id | 页/序 | 除税价 | 倍数 | 建议 |\n")
        fh.write("|---|---|---|---:|---|---:|---:|---|\n")
        for c in cands[:40]:
            fh.write("| %s | %s | %s | %s | p%s/%s | %s | %s | %s |\n" % (
                c["表05名"], c["库内名"], c["库内规格"], c["info_id"], c["页"], c["序"],
                c["除税价"], c["倍数"], c["建议kind"]))

    print("== 别名表候选（只出清单，未写 别名表.json）==")
    print("候选 %d 条；倍数>3 需先判口径 %d 条" % (len(cands), len(risky)))
    print("分族：%s" % dict(byfam))
    print("\n%-24s %-14s %-12s %-8s %-6s %s"
          % ("表05名", "库内名", "库内规格", "除税价", "倍数", "建议"))
    for c in cands[:18]:
        print("%-24s %-14s %-12s %-8s %-6s %s"
              % ((c["表05名"] or "")[:24], (c["库内名"] or "")[:14],
                 (c["库内规格"] or "")[:12], c["除税价"], c["倍数"], c["建议kind"]))
    print("\nCSV=%s\nMD=%s" % (cp, md))
    print("ALIAS_CANDIDATES=DONE 候选=%d 风险=%d" % (len(cands), len(risky)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
