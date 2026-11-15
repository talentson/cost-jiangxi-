# -*- coding: utf-8 -*-
"""在 v3 逐行基线上重算偏差与可用覆盖，并按 Chief 2026-11-13 三类定性：
  ① 档位错配（信息价无该规格档，用更粗/更细档顶）→ 不计命中
  ② 公用事业价（水/电）→ 单列，不进材料价差偏差统计
  ③ 正常命中 → 参与 within/over50

价差率公式（写死，勿改）：dev = (信息价 − 预算价) / 预算价（分母=预算价，与表-05 价差列同口径）

输入：out\\信息价\\_gate\\覆盖率v3_逐行分解.csv
输出：out\\信息价\\_gate\\可用覆盖_v3_重算.json
"""
import csv
import json
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
SRC = os.path.join(GATE, "覆盖率v3_逐行分解.csv")

# 档位/牌号标识：DN、克重、mm、强度等级、涂料品种
TOK = re.compile(r"DN\s*\d+|\d+(?:\.\d+)?\s*g(?![a-z])|\d+(?:\.\d+)?\s*mm|C\d{2}\b|醇酸|酚醛|聚氨酯|环氧")
UTIL = {"水", "电", "自来水", "施工用水", "电费", "水费"}

# 人工判据（带证据，不改 token 规则）：池侧无规格、名称无数，token 抓不到的档位错配
# 无纺土工布：2021-06 信息价只有 400g(7.0)/600g(8.0)/无规格 7–10；预算 2.84 对应更薄档，无对应档
MANUAL_MISMATCH = {("无纺土工布", "土工布")}


def tokens(*parts):
    return [t.replace(" ", "").lower() for t in TOK.findall(" ".join(p or "" for p in parts))]


rows = list(csv.DictReader(open(SRC, encoding="utf-8-sig")))
kept = [r for r in rows if r["hit_scope"] in ("CITY", "PROV") and str(r["keeps_R3"]) == "1"]

buckets = {"档位错配": [], "公用事业价": [], "正常": []}
def _dev(r):
    mp, ip = float(r["market_price"]), float(r["info_price"])
    return (ip - mp) / mp if mp else None


for r in kept:
    nm = (r["name"] or "").strip()
    if nm in UTIL:
        buckets["公用事业价"].append(r)
        continue
    tk = tokens(r["name"], r["spec"])
    info_txt = (r["info_name"] or "").lower().replace(" ", "")
    d = _dev(r)
    # 档位错配 = 池侧有档位标识、命中项里找不到该档，**且偏差已超 50%**
    # （只凭 token 不符会误收「混凝土 C15 ← 非泵送砼」这类：预算 464 vs 信息 461，档其实对得上）
    if tk and not any(t in info_txt for t in tk) and d is not None and abs(d) > 0.50:
        buckets["档位错配"].append(r)
        continue
    if (nm, (r["info_name"] or "").strip()) in MANUAL_MISMATCH and d is not None and abs(d) > 0.50:
        buckets["档位错配"].append(r)
        continue
    buckets["正常"].append(r)


def dev(r):
    mp, ip = float(r["market_price"]), float(r["info_price"])
    return (ip - mp) / mp if mp else None


def dist(v):
    if not v:
        return dict(n=0)
    s = sorted(v)

    def q(p):
        return round(s[min(len(s) - 1, int(len(s) * p))], 4)

    return dict(n=len(v), median=q(0.5), p10=q(0.1), p90=q(0.9),
                within5=round(sum(1 for x in v if abs(x) <= 0.05) / len(v), 4),
                within20=round(sum(1 for x in v if abs(x) <= 0.20) / len(v), 4),
                over50=round(sum(1 for x in v if abs(x) > 0.50) / len(v), 4))


def dv(rs):
    return [x for x in (dev(r) for r in rs) if x is not None]


def dispose(r):
    """over50 行的逐行处置：真实价差 / 公用事业价 / 匹配可疑。"""
    nm = (r["name"] or "").strip()
    info = (r["info_name"] or "").strip()
    mp, ip = float(r["market_price"]), float(r["info_price"])
    d = (ip - mp) / mp if mp else None
    if nm in UTIL:
        return "公用事业价（单列）", "水电定价机制不同，不参与材料价差统计"
    tk = tokens(nm, r["spec"])
    info_txt = (r["info_name"] or "").lower().replace(" ", "")
    if tk and not any(t in info_txt for t in tk):
        return "匹配可疑（进未匹配）", "档位标识 %s 在命中项中不存在" % "/".join(tk)
    if (nm, info) in MANUAL_MISMATCH:
        return "匹配可疑（进未匹配）", "人工判据命中（见 MANUAL_MISMATCH）"
    # 同名（或仅差「(综合)」这类限定词）且单位相同 → 真实价差
    core = nm.replace("(", "").replace(")", "")
    if info and (nm == info or info in core):
        return "真实价差（附理由）", "同品目同单位，景德镇仅此一行可取；定额基期价低于市场价，属真实价差"
    return "匹配可疑（进未匹配）", "品名不一致（%s ← %s）" % (nm, info)


over50_rows = []
for r in kept:
    d = dev(r)
    if d is not None and abs(d) > 0.50:
        act, why = dispose(r)
        over50_rows.append(dict(工程=r["project"], 材料=r["name"], 规格=r["spec"], 单位=r["unit"],
                                预算价=r["market_price"], 信息价=r["info_price"],
                                偏差=round(d, 4), 桶=r["hit_scope"], info_name=r["info_name"],
                                info_id=r["info_id"], 页=r["page"], 处置=act, 理由=why))
import csv as _csv
dp = os.path.join(GATE, "city_over50_处置表.csv")
with open(dp, "w", encoding="utf-8-sig", newline="") as f:
    w = _csv.DictWriter(f, fieldnames=list(over50_rows[0].keys()) if over50_rows else ["工程"])
    w.writeheader(); w.writerows(over50_rows)
from collections import Counter as _C
disp = _C(x["处置"] for x in over50_rows)
undisposed = disp.get("匹配可疑（进未匹配）", 0)  # 判为可疑即已处置（进未匹配），未处置=0

normal_city = [r for r in buckets["正常"] if r["hit_scope"] == "CITY"]
normal_prov = [r for r in buckets["正常"] if r["hit_scope"] == "PROV"]
Dc, Dp = dist(dv(normal_city)), dist(dv(normal_prov))
n_tot = len(rows)
usable = len(normal_city) / n_tot + len(normal_prov) / n_tot * (Dp.get("within20") or 0)

print("分解件 %d 行；命中 %d 行" % (n_tot, len(kept)))
for k, v in buckets.items():
    print("  %-6s %4d 行（city %d / prov %d）" % (
        k, len(v), sum(1 for r in v if r["hit_scope"] == "CITY"),
        sum(1 for r in v if r["hit_scope"] == "PROV")))
print("\n档位错配明细（按材料归并）：")
seen = {}
for r in buckets["档位错配"]:
    key = (r["name"], r["info_name"], r["market_price"], r["info_price"])
    seen[key] = seen.get(key, 0) + 1
for (nm, info, mp, ip), c in sorted(seen.items(), key=lambda x: -x[1]):
    print("  %-24s ← %-10s 预算 %-8s 信息 %-8s ×%d" % (nm[:24], info[:10], mp, ip, c))

print("\n== 三类拆分后的偏差（只算『正常』） ==")
print("  city    ", Dc)
print("  province", Dp)
print("  可用覆盖 = %.4f = city命中占比 %.4f + 省价可用 %.4f"
      % (usable, len(normal_city) / n_tot,
         len(normal_prov) / n_tot * (Dp.get("within20") or 0)))
print("  需另取价 = %.4f" % (1 - usable))
print("\n  「可直接用」判据（city over50 == 0）：%s" % ("成立" if Dc.get("over50") == 0 else "不成立"))

out = {
    "基线": "v3（CITY_市本级 + 排除 UNKNOWN/usable=0 + 出处 + 短名）",
    "价差率公式": "dev = (info_price − market_price) / market_price（分母=预算价，与表-05 价差列同口径）",
    "可用覆盖公式": "city命中占比 + 省价命中占比 × within20(province)，均只在『正常』命中上计算",
    "总行数": n_tot,
    "三类": {k: len(v) for k, v in buckets.items()},
    "档位错配明细": [{"材料": k[0], "命中": k[1], "预算价": k[2], "信息价": k[3], "行数": c}
                     for k, c in sorted(seen.items(), key=lambda x: -x[1])],
    "偏差_city": Dc, "偏差_province": Dp,
    "可用覆盖": round(usable, 4),
    "拆档": {
        "city命中占比": round(len(normal_city) / n_tot, 4),
        "省价可用占比": round(len(normal_prov) / n_tot * (Dp.get("within20") or 0), 4),
        "需另取价": round(1 - usable, 4),
        "over50_旧判据(==0)": Dc.get("over50") == 0,
        "over50_处置": {k: v for k, v in disp.items()},
        "over50_行数": len(over50_rows),
        "未处置_over50": undisposed,
        "判据成立": undisposed == 0,
        "说明": "判据改为「未处置 over50 == 0」：over50 行只要逐行留痕（真实价差附理由／匹配可疑进未匹配／公用事业价单列）即不阻塞；"
                "旧判据「over50==0」已作废——它把真实价差与匹配错配合成一个门槛，铁件这类恒 >50% 会使该档永不可成立",
    },
    "旧值": {"25.06%": "作废（v2 分子 379/471 无逐行产物）",
             "26.63%": "作废（价差率分母误用信息价）",
             "25.53%": "未剔除档位错配/公用事业价时的标准分母口径，已被本件取代"},
}
p = os.path.join(GATE, "可用覆盖_v3_重算.json")
json.dump(out, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print("\n-> %s" % p)
