# -*- coding: utf-8 -*-
"""硬错误闸门（2026-11-12 按 Chief 新口径重建）

闸门只认「硬错误」，分布离群不再是错误证据：
  H1 PRICE_NOT_POSITIVE   价格为空或 ≤0
  H2 PRICE_NOT_NUMERIC    价格不是纯数字（存成文本/含单位/含注记字符）
  H3 UNIT_MISSING         单位列为空
  H4 UNIT_UNRECOGNIZABLE  单位不在「基础单位 ∪ 可归到基础量纲的复合单位」内
  H5 NOTE_MISREAD         从注记/并词里误取价格（回扣伪行清单）

另出「价格离群待审清单」（PRICE_OUTLIER_REVIEW）：只登记，不置 usable=0。
输出：_gate/硬错误清单.csv、_gate/价格离群待审清单.csv、_gate/硬错误闸门.md
"""
import csv, os, re, sqlite3, sys
from collections import Counter, defaultdict
sys.path.insert(0, r"D:\dsh\计价软件\tools\info_price")
sys.stdout.reconfigure(encoding="utf-8")
import thesaurus as T
from gate_units import BASE, CONV, unit_ok

WS = r"D:\dsh\计价软件"
DB = os.path.join(WS, "out", "信息价", "info_price.sqlite")
GATE = os.path.join(WS, "out", "信息价", "_gate")


con = sqlite3.connect(DB)
con.row_factory = sqlite3.Row
cur = con.cursor()
cols = {r[1] for r in cur.execute("pragma table_info(info_price)")}
for c in ("hard_error", "review_flag"):
    if c not in cols:
        cur.execute("alter table info_price add column %s text" % c)

rows = [dict(r) for r in cur.execute("""
    select id,issue,page,seq,name,ifnull(spec,'') spec,ifnull(unit,'') unit,price,
           ifnull(usable,1) usable, ifnull(suspect_reason,'') suspect_reason,
           ifnull(spec_scale,'') spec_scale, typeof(price) ptype,
           ifnull(unit_norm,'') unit_norm, ifnull(unit_src,'') unit_src
    from info_price""")]
tot = len(rows)
print("全库 %d 行" % tot)

# ---- 伪行清单 → 命中集（H5）
pseudo = set()
pp = os.path.join(GATE, "伪行剔除清单.csv")
if os.path.exists(pp):
    for r in csv.DictReader(open(pp, encoding="utf-8-sig")):
        pseudo.add((r["页"], r["行序号"], r["材料名称"], r["误取数字"].split(".")[0]))
print("伪行清单 %d 条用于 H5 回扣" % len(pseudo))

hits = defaultdict(list)   # id -> [(code, detail)]
pending_infer = []         # 单位靠推断、原文不可识别的行（不进 hard_error）
cat = Counter()
for r in rows:
    rid = r["id"]
    p = r["price"]
    if p is None or p <= 0:
        hits[rid].append(("H1_PRICE_NOT_POSITIVE", "price=%r" % p))
    if r["ptype"] not in ("real", "integer"):
        hits[rid].append(("H2_PRICE_NOT_NUMERIC", "typeof=%s val=%r" % (r["ptype"], p)))
    ok, un, why = unit_ok(r["unit"])
    if not ok:
        # 已按「同名唯一」推断出单位：**不进 hard_error**（硬错误只表示真错误），
        # 改标 review_flag='INFERRED_PENDING'，等 30 条回原图抽检后再定去留。
        if r["unit_norm"] in BASE and r["unit_src"].startswith("推断"):
            pending_infer.append(rid)
        else:
            hits[rid].append(("H3_" + why, "unit=%r" % r["unit"]))
    key = (str(r["page"]), str(r["seq"]), r["name"], str(int(p)).split(".")[0] if p else "")
    if key in pseudo:
        hits[rid].append(("H5_NOTE_MISREAD", "命中伪行清单 误取 %s" % key[3]))

for rid, lst in hits.items():
    for c, _ in lst:
        cat[c] += 1
uniq = len(hits)
print("\n== 硬错误（按类别，一行可多类）==")
for c, n in cat.most_common():
    print("  %-26s %6d  %.3f%%" % (c, n, 100.0 * n / tot))
print("  %-26s %6d  %.3f%%  <- 唯一行数（闸门 0.5%%）" % ("唯一硬错误行", uniq, 100.0 * uniq / tot))

# ---- 分布离群（不阻断，只登记）
dist = defaultdict(list)
for r in rows:
    u = T.norm_unit(r["unit"])
    if u in CONV and r["price"] and r["price"] > 0:
        un, k = CONV[u]
        dist[(T.info_family_of(r["name"], r["spec"], r["unit"]), un)].append(r["price"] * k)


def pct(v, q):
    i = min(len(v) - 1, max(0, int(round(len(v) * q)) - 1))
    return v[i]


med = {}
for g, v in dist.items():
    v.sort()
    med[g] = pct(v, 0.5)

review = []
for r in rows:
    u = T.norm_unit(r["unit"])
    if u not in CONV or not r["price"] or r["price"] <= 0:
        continue
    un, k = CONV[u]
    g = (T.info_family_of(r["name"], r["spec"], r["unit"]), un)
    m = med.get(g)
    if not m:
        continue
    pn = r["price"] * k
    ratio = pn / m if pn >= m else m / pn
    if ratio > 2:
        review.append(dict(id=r["id"], 期次=r["issue"], 页=r["page"], 序号=r["seq"], 名称=r["name"],
                           规格=r["spec"], 单位=r["unit"], 原文价=r["price"], 归一价=round(pn, 4),
                           族=g[0], 量纲=un, 族中位=round(m, 4), 倍数=round(ratio, 1),
                           分组样本数=len(dist[g]),
                           初判="疑似真错" if ratio > 30 else "族分组过粗"))

print("\n== 分布离群（不阻断）==")
print("  PRICE_OUTLIER_REVIEW %d 行（%.2f%%），其中 >30× %d 行"
      % (len(review), 100.0 * len(review) / tot, sum(1 for x in review if x["倍数"] > 30)))

con.commit()

# ---- 落库标记
cur.execute("update info_price set hard_error=null, review_flag=null")
cur.executemany("update info_price set hard_error=? where id=?",
                [(','.join(c for c, _ in lst), rid) for rid, lst in hits.items()])
cur.executemany("update info_price set review_flag='PRICE_OUTLIER_REVIEW' where id=?",
                [(x["id"],) for x in review])
if pending_infer:
    cur.executemany("update info_price set review_flag='INFERRED_PENDING' where id=?",
                    [(i,) for i in pending_infer])
print("  单位推断待验 %d 行（review_flag='INFERRED_PENDING'，不记硬错误）" % len(pending_infer))
# 恢复此前「真错价」误置 usable=0 的行（硬错误行除外）
cur.execute("""update info_price set usable=1, suspect_reason=null
               where suspect_reason like '真错价%' and hard_error is null""")
con.commit()

with open(os.path.join(GATE, "硬错误清单.csv"), "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["期次", "页", "序号", "名称", "规格", "单位", "价格", "硬错误码", "明细"])
    for rid, lst in hits.items():
        r = next(x for x in rows if x["id"] == rid)
        for c, d in lst:
            w.writerow([r["issue"], r["page"], r["seq"], r["name"], r["spec"], r["unit"], r["price"], c, d])
review.sort(key=lambda x: -x["倍数"])
with open(os.path.join(GATE, "价格离群待审清单.csv"), "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(review[0].keys()))
    w.writeheader()
    w.writerows(review)

u1 = cur.execute("select count(*) from info_price where usable=1").fetchone()[0]
lines = ["# 硬错误闸门（2026-11-12 口径）", "",
         "闸门只认硬错误；族内分布离群不再作为错误证据（改登记 `PRICE_OUTLIER_REVIEW`）。", "",
         "| 类别 | 行数 | 占全库 |", "|---|---|---|"]
for c, n in cat.most_common():
    lines.append("| %s | %d | %.3f%% |" % (c, n, 100.0 * n / tot))
lines += ["| **唯一硬错误行** | **%d** | **%.3f%%** |" % (uniq, 100.0 * uniq / tot),
          "", "闸门：唯一硬错误率 ≤ 0.5%% → **%s**" % ("PASS" if uniq <= 0.005 * tot else "FAIL"),
          "", "## 价格离群待审（不阻断）", "",
          "| 项 | 行数 |", "|---|---|",
          "| PRICE_OUTLIER_REVIEW | %d |" % len(review),
          "| 其中 >30× | %d |" % sum(1 for x in review if x["倍数"] > 30),
          "", "说明：离群倍数以「族+量纲」中位为分母；族分组过粗时该清单会有大量假阳性，",
          "故只登记、不置 usable=0。旧文件 `真错价清单.csv` 已更名为 `价格离群待审清单.csv`。",
          "", "全库 usable=1 %d 行 / %d" % (u1, tot)]
open(os.path.join(GATE, "硬错误闸门.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
print("\n".join(lines[4:12]))
print("\n全库 usable=1 %d / %d" % (u1, tot))
print("-> _gate/硬错误清单.csv、价格离群待审清单.csv、硬错误闸门.md")
con.close()
