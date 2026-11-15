# -*- coding: utf-8 -*-
"""同名多计量单位检查（2026-11-14 定）。

背景：`电焊条` 同名 3 档，价格带宽 **1227%**——不是规格档问题，也不是 spec 合并，
而是**同一名称下混了按件 / 按 kg 两种计量**。这类若混进「档位校验」，会被判「档位不可比」
挡掉，而真正该做的是**修单位**；若混进「同名多价」，会被当成需人工择价，也错。

判据（可机检）：
  ① 同期、同名（`IP.norm` 归一后相等）下出现 **≥2 种单位**（`IP.unit_norm` 归一后不等）→ 命中本单；
  ② 每组的 `价格带宽 = max/min − 1` 一并给出，供判断“是不是单位差异导致的量级差”；
  ③ **不计入档位校验、不计入同名多价**；单独登记，等修单位后重跑。

用法：python tools\\real\\check_name_multi_unit.py [--issue 2021-06]
产物：out\\reports\\同名多单位_待核实.csv
退出码：0 = 跑完（有命中也是 0，这是登记不是门禁）。
"""
import argparse
import csv
import os
import sys
from collections import defaultdict

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(WS, "tools", "engine"))
import info_price as IP  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--issue", default="2021-06")
    ap.add_argument("--out", default=os.path.join(WS, "out", "reports",
                                                  "同名多单位_待核实.csv"))
    a = ap.parse_args()

    ip = IP.InfoPrice()
    con = ip._con()
    has_fix = "city_fix_note" in getattr(ip, "cols", ())
    rows = con.execute(
        "select name,spec,unit,price,city,price_scope"
        + (",city_fix_note" if has_fix else "")
        + " from info_price where issue=? and price is not null and price>0",
        (a.issue,)).fetchall()

    groups = defaultdict(list)
    for r in rows:
        d = dict(r) if not isinstance(r, dict) else r
        if d.get("usable") in (0,):        # 有 usable 列时排除不可用行
            continue
        groups[IP.norm(d.get("name"))].append(d)

    hits = []
    for norm_name, rs in groups.items():
        units = {IP.unit_norm(x.get("unit")) for x in rs}
        units.discard("")
        if len(units) < 2:
            continue
        prices = [float(x["price"]) for x in rs]
        lo, hi = min(prices), max(prices)
        band = (hi / lo - 1.0) if lo > 0 else None
        per_unit = defaultdict(list)
        for x in rs:
            per_unit[IP.unit_norm(x.get("unit")) or "(空)"].append(float(x["price"]))
        detail = "；".join("%s: %.2f～%.2f（%d 行）" % (u, min(v), max(v), len(v))
                         for u, v in sorted(per_unit.items()))
        hits.append({
            "期次": a.issue, "材料名": rs[0].get("name"),
            "单位种数": len(units), "单位": ",".join(sorted(units)),
            "价格带宽": ("%.2f%%" % (band * 100)) if band is not None else "",
            "低价": "%.2f" % lo, "高价": "%.2f" % hi, "命中行": len(rs),
            "分组": detail,
            "处置": "单位混用·待修单位，不计入档位校验/同名多价",
        })

    hits.sort(key=lambda x: -(float(x["价格带宽"].rstrip("%")) if x["价格带宽"] else 0))
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(hits[0].keys()) if hits else
                           ["期次", "材料名", "单位种数", "单位", "价格带宽", "低价",
                            "高价", "命中行", "分组", "处置"])
        w.writeheader()
        w.writerows(hits)

    # ① 剔除名单（给数据侧：这些名称不得进“档位带宽”统计）
    drop = os.path.join(os.path.dirname(a.out), "同名多单位_剔除名单.csv")
    with open(drop, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["期次", "材料名", "单位种数", "单位", "价格带宽", "行数",
                    "用途", "口径"])
        for h in hits:
            w.writerow([a.issue, h["材料名"], h["单位种数"], h["单位"], h["价格带宽"],
                        h["命中行"], "档位/带宽统计剔除",
                        "同名多单位：价格差主要来自计量单位不同，不是规格档"])

    # ② 单位内混规格：按「名称 + 单位」分组，行数≥2、带宽 > 200%
    #    镀锌钢管(热镀) 虽有 m/t 两种单位（进①剔除名单），但它的 m 组 10.29～7370 仍是
    #    同单位内混规格，两件事都要登记——不能因为进了多单位名单就漏掉单位内的档位问题。
    BAND_LIMIT = 2.0
    mix = []
    for norm_name, rs in groups.items():
        per_unit = defaultdict(list)
        for x in rs:
            per_unit[IP.unit_norm(x.get("unit")) or "(空)"].append(x)
        for u, grp in per_unit.items():
            if len(grp) < 2:
                continue
            prices = [float(x["price"]) for x in grp]
            lo, hi = min(prices), max(prices)
            if lo <= 0:
                continue
            band = hi / lo - 1.0
            if band <= BAND_LIMIT:
                continue
            specs = {str(x.get("spec") or "").strip() for x in grp}
            mix.append({"期次": a.issue, "材料名": grp[0].get("name"), "单位": u,
                        "价格带宽": "%.2f%%" % (band * 100),
                        "低价": "%.2f" % lo, "高价": "%.2f" % hi, "行数": len(grp),
                        "规格种数": len(specs - {""}),
                        "处置": "单位内规格混用·待回规格；不计入同名多价，也不得判档位不可比"})
    mix.sort(key=lambda x: -float(x["价格带宽"].rstrip("%")))
    mp = os.path.join(os.path.dirname(a.out), "单位内规格混用_待核实.csv")
    with open(mp, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["期次", "材料名", "单位", "价格带宽", "低价",
                                           "高价", "行数", "规格种数", "处置"])
        w.writeheader()
        w.writerows(mix)

    print("== %s 同名多单位（单位种数≥2）==" % a.issue)
    print("%-24s %-3s %-14s %-10s %s" % ("材料名", "单位", "带宽", "行数", "单位分组"))
    for h in hits[:15]:
        print("%-24s %-3d %-14s %-10d %s" % (h["材料名"], h["单位种数"], h["价格带宽"],
                                             h["命中行"], h["分组"][:60]))
    print("\n命中名称=%d 行合计=%d" % (len(hits), sum(h["命中行"] for h in hits)))
    print("CSV=%s" % a.out)
    print("剔除名单=%s（%d 名，供数据侧从档位带宽统计中摘出）" % (drop, len(hits)))
    print("\n== 单位内混规格（单单位、行≥2、带宽>200%%，单列，不混入多单位）==")
    print("%-24s %-6s %-14s %-5s %s" % ("材料名", "单位", "带宽", "行数", "规格种数"))
    for m in mix[:10]:
        print("%-24s %-6s %-14s %-5d %d" % (m["材料名"], m["单位"], m["价格带宽"],
                                            m["行数"], m["规格种数"]))
    print("命中名称=%d 行合计=%d\nCSV=%s"
          % (len(mix), sum(m["行数"] for m in mix), mp))
    print("MULTI_UNIT_CHECK=DONE 期次=%s 多单位=%d 单位内混规格=%d（登记，不作门禁）"
          % (a.issue, len(hits), len(mix)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
