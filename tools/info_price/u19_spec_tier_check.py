# -*- coding: utf-8 -*-
"""档位校验（Chief 2026-11-14 派工）：不是删别名，而是比规格档。

对省价桶那 157 行逐行：
  ① 从池材料名+spec 抽档位 token（350×150 / φ32 / C30 / DN100 …）；
  ② 在信息价同品名候选里找**同档**的行 → 能重新命中的记 id/价/偏差；
  ③ 池侧无档 且 信息价只有一档 → 允许命中（防过冲：脱模剂这类本来就单档）；
  ④ 其余 → 档位不符 / 档位不可比，不进命中。

输出：out\\信息价\\_gate\\省价档位校验_157行.csv + 新旧并列统计（不覆盖今日 304/58.88%/18.42%）
"""
import csv
import os
import re
import sqlite3
import statistics
import sys
from collections import Counter, defaultdict

sys.stdout.reconfigure(encoding="utf-8")
G = r"D:\dsh\计价软件\out\信息价\_gate"
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"

DIM = re.compile(r"\d+(?:\.\d+)?\s*[×x*]\s*\d+(?:\s*[×x*]\s*\d+)?")
PHI = re.compile(r"[Φφϕ⌀Ø]\s*\d+(?:\.\d+)?")
GRADE = re.compile(r"\bC\d{2}\b|\bM\d+(?:\.\d+)?\b")
DN = re.compile(r"DN\s*\d+", re.I)
# 用量型 spec（不是规格）→ 视为无档，并标 COLUMN_SHIFT 线索
QTY_SPEC = re.compile(r"^\s*\d+(?:\.\d+)?\s*(kg|t|m3|m2|m)\s*/\s*m2?\s*$", re.I)


def tokens(text):
    t = []
    t += [re.sub(r"\s+", "", x).lower().replace("x", "*") for x in DIM.findall(text or "")]
    t += [re.sub(r"\s+", "", x).upper() for x in PHI.findall(text or "")]
    t += [x.upper() for x in GRADE.findall(text or "")]
    t += [re.sub(r"\s+", "", x).upper() for x in DN.findall(text or "")]
    return t


con = sqlite3.connect("file:" + DB.replace("\\", "/") + "?mode=ro", uri=True)
cur = con.cursor()

rows = [r for r in csv.DictReader(open(os.path.join(G, "覆盖率v3_逐行分解.csv"), encoding="utf-8-sig"))
        if r["hit_scope"] == "PROV" and str(r["keeps_R3"]) == "1"]
alias_pairs = set()
for r in csv.DictReader(open(os.path.join(G, "省价别名跨品目_清单.csv"), encoding="utf-8-sig")):
    alias_pairs.add((r["池材料名"], r["命中信息价名"]))
susp = [r for r in rows if (r["name"].strip(), r["info_name"].strip()) in alias_pairs]
print("待校验 %d 行" % len(susp))

out = []
for r in susp:
    nm, sp, un, info = r["name"].strip(), (r["spec"] or "").strip(), (r["unit"] or "").strip(), r["info_name"].strip()
    pool_tok = tokens(nm + " " + sp)
    qty_like = bool(QTY_SPEC.match(sp))
    cands = cur.execute("""select id,ifnull(spec,''),price,page,seq,ifnull(price_scope,'')
                           from info_price where issue='2021-06' and name=? and ifnull(usable,1)=1 and price>0
                           order by price""", (info,)).fetchall()
    same = []
    for cid, csp, cprice, page, seq, scope in cands:
        if pool_tok and any(t in tokens(csp) or t in tokens(info + csp) for t in pool_tok):
            same.append((cid, csp, cprice, page, seq, scope))
    verdict, hit = "", None
    if qty_like:
        verdict = "spec 为用量非规格（COLUMN_SHIFT 线索）→ 不进命中"
    elif not pool_tok:
        if len(cands) <= 1:
            verdict = "池无档且信息价单档 → 允许命中"
            hit = cands[0] if cands else None
        else:
            verdict = "池无档但信息价多档（%d）→ 档位不可比" % len(cands)
    elif same:
        verdict = "可按正确档重新命中"
        hit = same[0]
    else:
        verdict = "同品名但无同档（信息价 %d 档）→ 档位不符" % len(cands)
    mp = float(r["market_price"])
    d = ((hit[2] - mp) / mp) if hit else None
    out.append(dict(工程=r["project"], 池材料=nm, 池规格=sp, 单位=un, 命中信息价名=info,
                    原取价=r["info_price"], 原info_id=r["info_id"],
                    校验结论=verdict,
                    可用档id=hit[0] if hit else "", 可用档spec=hit[1] if hit else "",
                    可用档价=hit[2] if hit else "", 可用档偏差=round(d, 4) if d is not None else ""))

p = os.path.join(G, "省价档位校验_157行.csv")
with open(p, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(out[0].keys()))
    w.writeheader()
    w.writerows(out)

cnt = Counter(x["校验结论"] for x in out)
print("\n校验结论分布：")
for k, v in cnt.most_common():
    print("   %-42s %d" % (k, v))

rehit = [x for x in out if x["校验结论"] == "可按正确档重新命中"]
allow = [x for x in out if x["校验结论"].startswith("池无档且信息价单档")]
print("\n可重新命中 %d 行；单档允许命中 %d 行" % (len(rehit), len(allow)))
for x in (rehit + allow)[:12]:
    print("   %-24s %-10s → id=%s spec=%-12s 价=%-8s 偏差=%s" % (
        x["池材料"][:24], x["校验结论"][:10], x["可用档id"], str(x["可用档spec"])[:12],
        x["可用档价"], x["可用档偏差"]))

# 新旧并列：旧 = 304 行保留（157 全剔）；新 = 304 + 可重新命中 + 单档允许
kept_old = [r for r in rows if (r["name"].strip(), r["info_name"].strip()) not in alias_pairs]


def dev_of(mp, ip):
    return (ip - mp) / mp if mp else None


def stats(vals):
    s = sorted(vals)
    q = lambda t: round(s[min(len(s) - 1, int(len(s) * t))], 4)
    return dict(n=len(vals), median=q(0.5),
                within20=round(sum(1 for x in vals if abs(x) <= 0.20) / len(vals), 4),
                over50=round(sum(1 for x in vals if abs(x) > 0.50) / len(vals), 4))


old_v = [x for x in (dev_of(float(r["market_price"]), float(r["info_price"])) for r in kept_old) if x is not None]
new_v = old_v + [x["可用档偏差"] for x in rehit] + \
        [round((float(x["可用档价"]) - float(0)) , 4) for x in []]  # 单档允许命中用小样本，稍后加
# 单档允许命中的偏差已在 CSV 里，取回
allow_dev = [x["可用档偏差"] for x in allow if x["可用档偏差"] != ""]
new_v = old_v + [x["可用档偏差"] for x in rehit] + allow_dev
print("\n== 新旧并列（不覆盖今日数） ==")
print("  旧（157 全剔）      ", stats(old_v))
print("  新（加回可重命中/单档允许）", stats(new_v))
print("\n-> %s" % p)
con.close()
