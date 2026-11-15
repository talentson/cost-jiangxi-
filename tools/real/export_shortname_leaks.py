# -*- coding: utf-8 -*-
"""导出「短名判据第②③条漏洞」的逐行清单，供数据侧与测试侧直接对照。

背景：判据文件（out\\qa\\判据_短名假匹配_20261113.md）第②③条各有一个漏口，
  把 22 行明显撞字的记录判成合法，导致 2,099 少算 22 行。本脚本把这 22 行落盘。

② 漏口：只要求单位同量纲，没要求名称是整词 → 水玻璃混凝土←水(m3, 4.45)
③ 漏口：startswith + unit 非空 就算前缀带规格 → 煤焦油←煤(kg, 0.31)
修正：② 加 name.endswith(info_name)；③ 要求 info_name 之后紧跟数字/规格符。
"""
import collections
import csv
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")
WS = r"D:\dsh\计价软件"
POOL = os.path.join(WS, "out", "信息价", "pool_level_map_v3.csv")
OUT = os.path.join(WS, "out", "信息价", "_gate", "短名判据漏洞_22行_20261113.csv")

UTIL = {"电", "水", "天然气", "煤气"}
UOK = {"kwh", "kw·h", "m3", "m³", "度"}
SPEC_HEAD = re.compile(r"^\s*[\d#φΦØ×xX*.]")


def main():
    raw = []
    for r in csv.DictReader(open(POOL, encoding="utf-8-sig")):
        raw.append({(k or "").lstrip("\ufeff"): v for k, v in r.items()})
    rows = [r for r in raw if r["level"] == "1"]
    out = []
    for r in rows:
        inf = (r["info_name"] or "").strip()
        nm = (r["name"] or "").strip()
        un = (r["unit"] or "").strip()
        if not inf or len(inf) > 2 or nm == inf:
            continue
        why = None
        if inf in UTIL and un.lower() in UOK and not nm.endswith(inf):
            why = "②只判量纲未判整词"
        elif (nm.startswith(inf) and un
              and not SPEC_HEAD.match(nm[len(inf):])
              and not (inf in UTIL and un.lower() in UOK)):
            why = "③前缀后不是规格"
        if why:
            out.append({"漏洞条款": why, "member_code": r["member_code"],
                        "name": nm, "info_name": inf, "unit": un,
                        "info_unit": "", "price": r["price"],
                        "issue": r["issue"], "city": r["city"],
                        "family": r["family"]})

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    if out:
        with open(OUT, "w", encoding="utf-8-sig", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(out[0].keys()))
            w.writeheader()
            w.writerows(out)

    c = collections.Counter(x["漏洞条款"] for x in out)
    print("漏洞行合计 %d 行 → %s" % (len(out), OUT))
    for k, v in c.items():
        print("  %-16s %d 行" % (k, v))
    print("\n按 材料←命中 归并：")
    g = collections.Counter((x["name"], x["info_name"], x["unit"], x["price"]) for x in out)
    for (nm, inf, un, pr), n in g.most_common():
        print("  %-14s ← %-4s 单位=%-3s 价=%-7s ×%d" % (nm[:14], inf, un, pr, n))
    print("\n判据修正后：④ 由 2,099 → %d；分项 418+0+5+%d = %d"
          % (2099 + len(out), 2099 + len(out), 418 + 0 + 5 + 2099 + len(out)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
