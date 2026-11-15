# -*- coding: utf-8 -*-
"""档位校验 v2（Chief 2026-11-14 裁定）：
  ① `池材料名 ⊂ 信息价名` → 同品目，允许命中，标 info_name_more_specific（不得因“非整词”排除）；
  ② 信息价 spec 为用量/单位形态（0.2kg/m²、m3、kg）→ 判 COLUMN_SHIFT，暂不判定；
  ③ 三条硬断言：挡掉 ⊆ 多档∧带宽>20%（≤161）；池无档∧信息无档 命中数不得下降（301）；池有档∧信息无档==0。

输出：out\\信息价\\_gate\\档位校验v2_断言与带宽.csv、新旧并列统计（不覆盖 304/58.88%/18.42%）
"""
import csv
import os
import re
import sqlite3
import sys
from collections import Counter, defaultdict

sys.stdout.reconfigure(encoding="utf-8")
G = r"D:\dsh\计价软件\out\信息价\_gate"
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
QTY = re.compile(r"^\s*\d+(?:\.\d+)?\s*(kg|t|m3|m2|m|㎡|m²)\s*(/\s*m2?|\s*/\s*㎡)?\s*$", re.I)
UNITWORD = {"m3", "m2", "kg", "t", "m", "个", "套", "块", "根", "台", "组", "副", "片", "条", "支", "对", "座", "樘", "件"}


def is_qty_spec(sp):
    s = (sp or "").strip()
    if not s:
        return False
    if s.lower() in UNITWORD:
        return True
    return bool(QTY.match(s))


con = sqlite3.connect("file:" + DB.replace("\\", "/") + "?mode=ro", uri=True)
cur = con.cursor()
rows = [r for r in csv.DictReader(open(os.path.join(G, "覆盖率v3_逐行分解.csv"), encoding="utf-8-sig"))
        if r["hit_scope"] in ("CITY", "PROV") and str(r["keeps_R3"]) == "1"]
print("命中总数 %d（CITY %d / PROV %d）" % (
    len(rows), sum(1 for r in rows if r["hit_scope"] == "CITY"),
    sum(1 for r in rows if r["hit_scope"] == "PROV")))


def info_specs(name):
    return cur.execute("""select id,ifnull(spec,''),price from info_price
                          where issue='2021-06' and name=? and ifnull(usable,1)=1 and price>0""",
                       (name,)).fetchall()


combo = Counter()
detail = []
for r in rows:
    pool_sp = (r["spec"] or "").strip()
    specs = info_specs(r["info_name"].strip())
    info_has = any((s[1] or "").strip() for s in specs)
    combo[("池有档" if pool_sp else "池无档", "信息有档" if info_has else "信息无档")] += 1
    if pool_sp or not info_has:
        continue
    prices = [s[2] for s in specs]
    lo, hi = min(prices), max(prices)
    bw = (hi - lo) / lo if lo else 9
    qty = any(is_qty_spec(s[1]) for s in specs)
    if len(specs) <= 1:
        cls = "单档·必须命中" + ("（spec 为用量形态→COLUMN_SHIFT）" if qty else "")
    elif bw <= 0.20:
        cls = "多档但带宽≤20%·取中位并标注"
    else:
        cls = "多档且带宽>20%·判不可比"
    detail.append(dict(工程=r["project"], 池材料=r["name"], 池规格=pool_sp, 单位=r["unit"],
                       信息价名=r["info_name"], 档数=len(specs), 最低=lo, 最高=hi,
                       带宽=round(bw, 4), 判法=cls))

c = Counter(x["判法"] for x in detail)
print("\n820 命中按档位切分：")
for k, v in combo.items():
    print("   %-18s %d" % ("×".join(k), v))
print("\n池无档×信息有档 %d 行再三分：" % len(detail))
for k, v in Counter(x["判法"] for x in detail).most_common():
    print("   %-34s %d" % (k, v))

# 断言
asserts = []
asserts.append(("② 池无档∧信息无档 命中数 == 301",
                combo[("池无档", "信息无档")] == 301, combo[("池无档", "信息无档")]))
asserts.append(("③ 池有档∧信息无档 == 0", combo[("池有档", "信息无档")] == 0,
                combo[("池有档", "信息无档")]))
blocked = c.get("多档且带宽>20%·判不可比", 0)
asserts.append(("① 挡掉行数 ≤ 161", blocked <= 161, blocked))
print("\n== 断言 ==")
for name, ok, val in asserts:
    print("   %s %-40s 实测=%s" % ("PASS" if ok else "FAIL", name, val))

p = os.path.join(G, "档位校验v2_断言与带宽.csv")
with open(p, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["工程", "池材料", "池规格", "单位", "信息价名", "档数",
                                      "最低", "最高", "带宽", "判法"])
    w.writeheader()
    w.writerows(detail)
print("\n-> %s（%d 行，逐行带宽可复算）" % (p, len(detail)))

# 裁定落地：⊂ 同品目 → 命中的恢复
sub = [r for r in rows if r["hit_scope"] == "PROV" and r["name"].strip()
       and r["name"].strip() in r["info_name"].strip() and r["name"].strip() != r["info_name"].strip()]
qty_sub = [r for r in sub if is_qty_spec((r["spec"] or ""))]
revive = [r for r in sub if not is_qty_spec((r["spec"] or ""))]
print("\n⊂ 同品目候选 %d 行：恢复命中 %d 行（标 info_name_more_specific）／用量形态转 COLUMN_SHIFT %d 行"
      % (len(sub), len(revive), len(qty_sub)))
for r in revive[:6]:
    print("   恢复：%-10s ← %-22s spec=%r" % (r["name"][:10], r["info_name"][:22], (r["spec"] or "")))
for r in qty_sub[:6]:
    print("   COLUMN_SHIFT：%-10s spec=%r（用量非规格）" % (r["name"][:10], (r["spec"] or "")))


def dev(r):
    mp = float(r["market_price"]); ip = float(r["info_price"])
    return (ip - mp) / mp if mp else None


def stats(v):
    s = sorted(v)
    q = lambda t: round(s[min(len(s) - 1, int(len(s) * t))], 4)
    return dict(n=len(v), median=q(0.5),
                within20=round(sum(1 for x in v if abs(x) <= 0.20) / len(v), 4),
                over50=round(sum(1 for x in v if abs(x) > 0.50) / len(v), 4))


alias = set()
for r in csv.DictReader(open(os.path.join(G, "省价别名跨品目_清单.csv"), encoding="utf-8-sig")):
    alias.add((r["池材料名"], r["命中信息价名"]))
prov = [r for r in rows if r["hit_scope"] == "PROV"]
old_kept = [r for r in prov if (r["name"].strip(), r["info_name"].strip()) not in alias]
old_v = [x for x in (dev(r) for r in old_kept) if x is not None]
revive_v = [x for x in (dev(r) for r in revive) if x is not None]
print("\n== 新旧并列（省价桶，不覆盖今日数） ==")
print("  旧（157 全剔）        ", stats(old_v))
print("  新（+⊂ 同品目恢复 %d）" % len(revive), stats(old_v + revive_v))
con.close()
