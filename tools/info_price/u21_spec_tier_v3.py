# -*- coding: utf-8 -*-
"""档位校验 v3（Chief 2026-11-14 三条裁定）：
  口径顺序死定：COLUMN_SHIFT 检查 -> 同单位 -> spec 空不算档 -> 单档/带宽 -> 命中判定
  ① 带宽必须限同单位（剔除同名多单位，引擎 51 名/1,188 行名单口径）
  ② spec 为空不算「有档」（不可比）
  ③ 档位判定一律回库读 info_price.spec，不用分解件（分解件无 info_spec 列）
输出：out\\信息价\\_gate\\档位校验v3_逐行带宽.csv + 汇总；与 304/58.88%/18.42% 并列不覆盖
"""
import csv, os, re, sqlite3, sys
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")
G = r"D:\dsh\计价软件\out\信息价\_gate"
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
QTY = re.compile(r"^\s*\d+(?:\.\d+)?\s*(kg|t|m3|m2|m|㎡|m²|块|个|套)\s*(/\s*m2?|\s*/\s*㎡)?\s*$", re.I)
UNITWORD = {"m3","m2","kg","t","m","个","套","块","根","台","组","副","片","条","支","对","座","樘","件","工日","元"}

def is_qty_spec(sp):
    s = (sp or "").strip()
    if not s: return False
    if s.lower() in UNITWORD: return True
    return bool(QTY.match(s))

def unorm(u):
    return (u or "").strip().lower().replace("㎡","m2").replace("m²","m2").replace("立方米","m3")

con = sqlite3.connect("file:" + DB.replace("\\","/") + "?mode=ro", uri=True)
cur = con.cursor()

# 一次性取 2021-06 全库行，按 name 建组
byname = defaultdict(list)
for iid, nm, sp, un, pr, city, lvl in cur.execute(
        """select id, name, ifnull(spec,''), ifnull(unit,''), price, ifnull(city,''), ifnull(level,0)
           from info_price where issue='2021-06' and ifnull(usable,1)=1 and price>0"""):
    byname[(nm or "").strip()].append((iid, sp, un, pr, city, lvl))
print("库内 2021-06 可用行 %d，名称 %d 个" % (sum(len(v) for v in byname.values()), len(byname)))

# 同名多单位名单（自算，与引擎 51 名对齐用）
multi_unit = {nm for nm, rs in byname.items() if len({unorm(u) for _,_,u,_,_,_ in rs}) >= 2}
print("同名多单位名称（自算）: %d 个，行数 %d" % (len(multi_unit),
      sum(len(v) for k,v in byname.items() if k in multi_unit)))

rows = [r for r in csv.DictReader(open(os.path.join(G, "覆盖率v3_逐行分解.csv"), encoding="utf-8-sig"))
        if r["hit_scope"] in ("CITY","PROV") and str(r["keeps_R3"]) == "1"]
print("命中 %d（CITY %d / PROV %d）" % (len(rows), sum(1 for r in rows if r["hit_scope"]=="CITY"),
                                       sum(1 for r in rows if r["hit_scope"]=="PROV")))

combo = Counter(); detail = []
for r in rows:
    pool_sp = (r["spec"] or "").strip()
    nm = r["info_name"].strip()
    iid = (r["info_id"] or "").strip()
    cand = byname.get(nm, [])
    # 只取该命中的单位口径（同单位）
    pu = unorm(r["unit"])
    same_u = [x for x in cand if unorm(x[2]) == pu]
    has_any_spec = any((x[1] or "").strip() for x in cand)
    # 信息价侧 spec 形态：用量形态 -> COLUMN_SHIFT
    qty_rows = [x for x in cand if is_qty_spec(x[1])]
    real_spec = [x for x in cand if (x[1] or "").strip() and not is_qty_spec(x[1])]
    info_has = bool(real_spec)          # spec 空 / 用量形态 都不算「有档」
    combo[("池有档" if pool_sp else "池无档", "信息有档" if info_has else "信息无档")] += 1
    if pool_sp or not info_has:
        # 池有档 或 信息无档：不参与带宽
        if pool_sp and not has_any_spec:
            pass
        continue
    grp = same_u if same_u else cand
    if len({unorm(x[2]) for x in grp}) >= 2:
        cls = "同名多单位·不判档（列错位/单位混用）"
    else:
        prices = [x[3] for x in grp if (x[1] or "").strip() and not is_qty_spec(x[1])]
        if len(prices) <= 1:
            cls = "单档·必须命中"
        else:
            lo, hi = min(prices), max(prices)
            bw = (hi - lo)/lo if lo else 9
            cls = "多档·带宽≤20%·取中位并标注" if bw <= 0.20 else "多档·带宽>20%·判不可比"
    prices_all = [x[3] for x in grp]
    lo2, hi2 = min(prices_all), max(prices_all)
    detail.append(dict(工程=r["project"], 池材料=r["name"], 池规格=pool_sp, 单位=r["unit"],
                        信息价名=nm, info_id=iid, 同名行数=len(cand), 同单位行数=len(same_u),
                        规格档数=len(real_spec), 用量形态行=len(qty_rows),
                        最低=round(lo2,4), 最高=round(hi2,4),
                        带宽=round((hi2-lo2)/lo2, 4) if lo2 else "",
                        判法=cls))
c = Counter(x["判法"] for x in detail)
print("\n820 命中按档位重切（v3 口径：同单位 + spec空不算档 + 用量形态前置）：")
for k, v in combo.items(): print("   %-18s %d" % ("×".join(k), v))
print("\n池无档×信息有档 %d 行三分：" % len(detail))
for k, v in c.most_common(): print("   %-34s %d" % (k, v))

blocked = c.get("多档·带宽>20%·判不可比", 0)
asrts = [("① 挡掉 ≤161", blocked <= 161, blocked),
         ("② 池无档∧信息无档 未下降(≥301)", combo[("池无档","信息无档")] >= 301, combo[("池无档","信息无档")]),
         ("③ 池有档∧信息无档 ==0", combo[("池有档","信息无档")] == 0, combo[("池有档","信息无档")])]
print("\n== 断言 ==")
for n, ok, v in asrts: print("   %s %-32s 实测=%s" % ("PASS" if ok else "FAIL", n, v))

p = os.path.join(G, "档位校验v3_逐行带宽.csv")
with open(p, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(detail[0].keys())); w.writeheader(); w.writerows(detail)
print("\n-> %s（%d 行）" % (p, len(detail)))
