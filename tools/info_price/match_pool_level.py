# -*- coding: utf-8 -*-
"""用省信息价给 material_swap_pool 标注来源级别并补参考价（只读 gld.sqlite，结果另存）。

级别定义：
  level 1 = 省信息价（本库，带期号/城市）
  level 3 = 已有 sjms/.jgs/市场价（仅统计，不覆盖）
  level 0 = 无来源

输出：
  out\信息价\pool_level_map.csv   （member_code,name,spec,unit,family,level,issue,city,price,match_kind）
  out\信息价\level_stats.json     （覆盖统计）
"""
import argparse
import json
import os
import re
import sqlite3

NORM = [
    ("Φ", "φ"), ("Φ", "φ"), ("φ", "φ"),
    ("㎜", "mm"), ("mm²", "mm2"), ("mm³", "mm3"),
    ("（", "("), ("）", ")"), ("，", ","), ("／", "/"),
    ("米", "m"), ("米²", "m2"), ("米³", "m3"),
]


def norm(s):
    if s is None:
        return ""
    s = str(s).strip()
    for a, b in NORM:
        s = s.replace(a, b)
    s = s.replace(" ", "").replace("\u3000", "")
    s = re.sub(r"[()（）]", "", s)
    s = s.lower()
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gld", default=r"D:\dsh\计价软件\out\gld.sqlite")
    ap.add_argument("--info", default=r"D:\dsh\计价软件\out\信息价\info_price.sqlite")
    ap.add_argument("--out", default=r"D:\dsh\计价软件\out\信息价")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    inf = sqlite3.connect(args.info)
    ic = inf.cursor()
    # 统一名称索引：name|spec|unit / name|unit / name
    idx3, idx2, idx1 = {}, {}, {}
    for name, spec, unit, city, price, issue in ic.execute(
            "select name,spec,unit,city,price,issue from info_price where price is not null"):
        n, sp, u = norm(name), norm(spec), norm(unit)
        key3 = f"{n}|{sp}|{u}"
        key2 = f"{n}|{u}"
        rec = (issue, city, price)
        idx3.setdefault(key3, rec)
        idx2.setdefault(key2, rec)
        idx1.setdefault(n, rec)
    inf.close()

    gld = sqlite3.connect(f"file:{args.gld}?mode=ro", uri=True)
    gc = gld.cursor()
    rows = gc.execute("select member_code,member_name,grade,spec,price_unit,family,price,price_status from material_swap_pool").fetchall()
    gld.close()

    out_rows = []
    stats = {"total": len(rows), "level1": 0, "level3": 0, "level0": 0,
             "match3": 0, "match2": 0, "match1": 0, "filled_price": 0}
    for code, name, grade, spec, unit, family, price, status in rows:
        n, sp, u = norm(name), norm(spec), norm(unit)
        m = idx3.get(f"{n}|{sp}|{u}")
        kind = "name+spec+unit"
        if not m:
            m = idx2.get(f"{n}|{u}")
            kind = "name+unit"
        if not m:
            m = idx1.get(n)
            kind = "name"
        if m:
            issue, city, p = m
            lvl = 1
            stats["level1"] += 1
            stats["match3" if kind == "name+spec+unit" else ("match2" if kind == "name+unit" else "match1")] += 1
            if price is None or float(price) <= 0:
                stats["filled_price"] += 1
                out_rows.append((code, name, grade, spec, unit, family, lvl, issue, city, p, kind))
                continue
        else:
            lvl = 3 if price and float(price) > 0 else 0
            issue = city = ""
            p = price
            kind = ""
        stats["level3" if lvl == 3 else "level0"] += 1 if lvl != 1 else 0
        out_rows.append((code, name, grade, spec, unit, family, lvl, issue, city, p, kind))
    import csv
    outp = os.path.join(args.out, "pool_level_map.csv")
    with open(outp, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["member_code", "name", "grade", "spec", "unit", "family",
                    "level", "issue", "city", "price", "match_kind"])
        w.writerows(out_rows)
    with open(os.path.join(args.out, "level_stats.json"), "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)
    print(json.dumps(stats, ensure_ascii=False, indent=2))
    print("SAVED", outp)


if __name__ == "__main__":
    main()
