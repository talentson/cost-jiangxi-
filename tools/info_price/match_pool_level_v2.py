# -*- coding: utf-8 -*-
"""material_swap_pool ↔ 省信息价 的第二版匹配（名称最长公共子串 + 规格/单位相容）。

只读 gld.sqlite，输出映射与统计到 out\信息价\。
"""
import argparse
import json
import os
import re
import sqlite3
import csv
from collections import defaultdict


def clean(s):
    if not s:
        return ""
    s = str(s)
    for a, b in [("Φ", "φ"), ("φ", "φ"), ("㎜", "mm"), ("mm²", "mm2"), ("（", "("), ("）", ")")]:
        s = s.replace(a, b)
    return re.sub(r"\s+", "", s)


def nums(s):
    return set(re.findall(r"\d+(?:\.\d+)?", s or ""))


def cjk(s):
    return "".join(ch for ch in (s or "") if "\u4e00" <= ch <= "\u9fff")


def lcs_len(a, b):
    if not a or not b:
        return 0
    best = 0
    prev = [0] * (len(b) + 1)
    for i in range(1, len(a) + 1):
        cur = [0] * (len(b) + 1)
        for j in range(1, len(b) + 1):
            if a[i - 1] == b[j - 1]:
                cur[j] = prev[j - 1] + 1
                if cur[j] > best:
                    best = cur[j]
            else:
                cur[j] = 0
        prev = cur
    return best


UNIT_EQ = [("t", "t"), ("m3", "m3"), ("m2", "m2"), ("m", "m"), ("kg", "kg"), ("套", "套"), ("个", "个"), ("只", "只")]


def unit_ok(u1, u2):
    u1, u2 = clean(u1), clean(u2)
    if not u1 or not u2:
        return True
    return u1 == u2


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gld", default=r"D:\dsh\计价软件\out\gld.sqlite")
    ap.add_argument("--info", default=r"D:\dsh\计价软件\out\信息价\info_price.sqlite")
    ap.add_argument("--out", default=r"D:\dsh\计价软件\out\信息价")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    inf = sqlite3.connect(args.info)
    ic = inf.cursor()
    by_name = defaultdict(list)
    for name, spec, unit, city, price, issue in ic.execute(
            "select name,spec,unit,city,price,issue from info_price where price is not null"):
        by_name[clean(name)].append((spec, unit, city, price, issue))
    inf.close()

    gld = sqlite3.connect(f"file:{args.gld}?mode=ro", uri=True)
    gc = gld.cursor()
    pool = gc.execute(
        "select member_code,member_name,grade,spec,price_unit,family,price,price_status from material_swap_pool"
    ).fetchall()
    gld.close()

    cache = {}

    def match(name, spec, unit):
        key = (name, spec, unit)
        if key in cache:
            return cache[key]
        cn = cjk(name)
        best = None
        if cn:
            for iname, recs in by_name.items():
                if not recs:
                    continue
                r = lcs_len(cn, iname)
                if r < 2:
                    continue
                # 规格/单位相容
                for sp, un, city, price, issue in recs[:5]:
                    if not unit_ok(unit, un):
                        continue
                    score = r / max(len(cn), len(iname))
                    if r >= 3:
                        best = (iname, issue, city, price, round(score, 3), r)
                        break
                if best:
                    break
        cache[key] = best
        return best

    rows, stats = [], {"total": len(pool), "level1": 0, "level3": 0, "level0": 0, "filled": 0}
    for code, name, grade, spec, unit, family, price, status in pool:
        m = match(name, spec, unit)
        if m:
            iname, issue, city, iprice, score, r = m
            lvl = 1
            stats["level1"] += 1
            if not price or float(price) <= 0:
                stats["filled"] += 1
            rows.append((code, name, spec, unit, family, lvl, iname, issue, city, iprice, score, r))
        else:
            lvl = 3 if price and float(price) > 0 else 0
            stats["level3" if lvl == 3 else "level0"] += 1
            rows.append((code, name, spec, unit, family, lvl, "", "", "", price, "", ""))
    with open(os.path.join(args.out, "pool_level_map_v2.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["member_code", "name", "spec", "unit", "family", "level",
                    "info_name", "issue", "city", "price", "score", "lcs"])
        w.writerows(rows)
    with open(os.path.join(args.out, "level_stats_v2.json"), "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)
    print(json.dumps(stats, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
