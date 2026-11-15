# -*- coding: utf-8 -*-
"""v4：v3 + 过滤 usable=0 与 price_scope=UNKNOWN、代表行优先可用行、池侧补出处。原始 v3 文件保持不动。

池匹配 v3（Chief 2026-11-11 口径，最终版）：

口径（写死，进 信息价库规格.md）：
  1) 相似度 = lcs_ratio_raw(**名称+规格合成串**, 信息价名称+规格合成串) ≥ 0.60，且 lcs_ratio_raw 不归族；
  2) 闸门顺序：非材料项 → 族 → **品目同一** → 规格档 → 单位三层（same/convertible/derivation 需登记/illegal）；
  3) 单位：t↔kg、m3↔L 为 convertible（先过品目+规格）；块↔m2 等需 out\\信息价\\换算规则.json 登记；
     未登记即「单位不可换算」，不许算；
  4) 归因七类：信息价确无此项 / 品目不同 / 规格档不符 / 单位可换算·需规格推导 / 单位不可换算 /
     非材料项（其他材料费·人工·机械）/ 沥青族排除；
  5) 非材料项（以「元」计量，或名称含 费/调整）**剔出分母**，单独计数；
  6) 沥青族（match_suspect）本轮排除，不参与任何统计。

输出：pool_level_map_v3.csv、level_stats_v3.json、v2_to_v3_替换登记.md（四列 + 规格塞name 占比）
"""
import csv, json, os, re, sqlite3, sys
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")
WS = r"D:\dsh\计价软件"
sys.path.insert(0, os.path.join(WS, "tools", "info_price"))
import thesaurus as T

GLD = os.path.join(WS, "out", "gld.sqlite")
INFO = os.path.join(WS, "out", "信息价", "info_price.sqlite")
OUT = os.path.join(WS, "out", "信息价")
RULES = json.load(open(os.path.join(OUT, "换算规则.json"), encoding="utf-8"))

CATS = ["信息价确无此项", "品目不同", "规格档不符", "单位可换算·需规格推导",
        "单位不可换算", "非材料项", "沥青族排除"]

# ---------------- 信息价索引（去重：name+spec+unit，保留代表行）
con = sqlite3.connect("file:" + INFO + "?mode=ro", uri=True)
cols = {r[1] for r in con.execute("pragma table_info(info_price)")}
cond = ["price>0"]
if "unit_status" in cols:
    cond.append("(unit_status is null or unit_status='VERIFIED')")
if "match_suspect" in cols:
    cond.append("ifnull(match_suspect,0)=0")
# v4：只允许可用行、排除城市未知口径（水泥 32.5/42.5/52.5 那类坏源行就是 usable=0+UNKNOWN）
if "usable" in cols:
    cond.append("ifnull(usable,1)=1")
if "price_scope" in cols:
    cond.append("ifnull(price_scope,'')<>'UNKNOWN'")
sql = ("select name,ifnull(spec,''),ifnull(unit,''),city,price,issue,id,ifnull(page,'') from info_price where "
       + " and ".join(cond) + " order by (issue='2021-06') desc, issue desc")
info = defaultdict(dict)
for nm, sp, un, city, price, issue, _id, _page in con.execute(sql):
    fam = T.info_family_of(nm, sp, un)
    key = (nm, sp, un)
    node = dict(name=nm, spec=sp, unit=un, city=city, price=price, issue=issue,
                id=_id, page=_page, text=T.match_text(nm, sp))
    if key not in info[fam]:            # 代表行：SQL 已按 2021-06 优先+期次降序，首见即代表
        info[fam][key] = node           # （v4 不再另设替换规则，避免把 2021-06 换成更晚期次）
con.close()
info_list = {f: list(v.values()) for f, v in info.items()}
print("信息价去重后 %d 条（族 %d）" % (sum(len(v) for v in info_list.values()), len(info_list)))

# ---------------- 池
g = sqlite3.connect("file:" + GLD + "?mode=ro", uri=True)
pool = g.execute("""select member_code,member_name,ifnull(spec,''),ifnull(price_unit,''),
                           ifnull(family,''),price,ifnull(price_status,'')
                    from material_swap_pool""").fetchall()
g.close()
print("池行 %d" % len(pool))

NONMAT_RE = re.compile(r"费|调整|人工|机械台班$")
NONMAT_UNIT = re.compile(r"元|%|项|工日")


def is_non_material(name, unit):
    u = T.norm_unit(unit)
    return bool(NONMAT_UNIT.search(u)) or bool(NONMAT_RE.search(name or ""))


def match(name, spec, unit):
    """返回 (level, category, info_row, score)。闸门顺序：族 → 品目 → 规格 → 单位。"""
    fam = T.classify(name, spec, unit)["family"]
    if fam == "沥青":
        return None, "沥青族排除", None, 0.0
    cands = info_list.get(fam)
    if not cands:
        return None, "信息价确无此项", None, 0.0
    ptext = T.match_text(name, spec)
    pset = set(ptext)                    # 预筛：与候选名无 ≥2 个共同字符的直接跳过
    best, best_s = None, 0.0
    tmp_cat = None
    for c in cands:
        if len(pset & set(c["text"])) < 2:
            continue
        if T.exclusive_conflict(name, c["name"]):
            tmp_cat = tmp_cat or "品目不同"
            continue
        if not T.item_compatible(name, c["name"], fam)[0]:
            tmp_cat = tmp_cat or "品目不同"
            continue
        if not T.spec_compatible(name, spec, c["name"], c["spec"])[0]:
            tmp_cat = tmp_cat or "规格档不符"
            continue
        layer = T.unit_layer(unit, c["unit"], RULES)
        if layer == "illegal":
            tmp_cat = tmp_cat or "单位不可换算"
            continue
        if layer == "derivation":
            tmp_cat = tmp_cat or "单位可换算·需规格推导"
            continue
        s = T.lcs_ratio_raw(ptext, c["text"])
        if s < 0.60:
            continue
        if s > best_s:
            best_s, best = s, c
    if best:
        return 1, "", best, best_s
    return None, (tmp_cat or "信息价确无此项"), None, 0.0


rows = []
st = Counter({k: 0 for k in CATS})
fam_stat = defaultdict(Counter)
spec_in_name = 0
_memo = {}


def match_cached(name, spec, unit):
    k = (name, spec, unit)
    if k in _memo:
        return _memo[k]
    r = match(name, spec, unit)
    _memo[k] = r
    return r


for i, (code, name, spec, unit, family, price, status) in enumerate(pool, 1):
    if i % 5000 == 0:
        print("  ... %d/%d  level1=%d 非材料=%d" % (i, len(pool), st["level1"], st["非材料项"]), flush=True)
    if is_non_material(name, unit):
        st["非材料项"] += 1
        rows.append((code, name, spec, unit, family, "", "非材料项", "", "", "", "", "", "", ""))
        continue
    if not spec and re.search(r"\d", name or ""):
        # 仅作统计标记（「规格塞在 name 里」的占比），**不产生价格、不参与判价**，勿当漏洞改。
        spec_in_name += 1
    lvl, cat, c, s = match_cached(name, spec, unit)
    has_price = bool(price) and float(price) > 0
    if lvl == 1:
        rows.append((code, name, spec, unit, family, 1, "", c["name"], c["issue"], c["city"],
                     c["price"], round(s, 3), c["id"], "id=%s｜%s｜p%s" % (c["id"], c["issue"], c["page"])))
        st["level1"] += 1
    else:
        lvl2 = 3 if has_price else 0
        rows.append((code, name, spec, unit, family, lvl2, cat, "", "", "", "", "", "", ""))
        st["level%d" % lvl2] += 1
        st[cat] += 1
    fam_stat[family or "未归类"]["lv%d" % (lvl or (3 if has_price else 0))] += 1
    fam_stat[family or "未归类"]["rows"] += 1

denom = len(pool) - st["非材料项"]
with open(os.path.join(OUT, "pool_level_map_v4.csv"), "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f)
    w.writerow(["member_code", "name", "spec", "unit", "family", "level", "category",
                "info_name", "issue", "city", "price", "score", "source_id", "source_line"])
    w.writerows(rows)
stats = dict(total=len(pool), denominator=denom, non_material=st["非材料项"],
             level1=st["level1"], level3=st["level3"], level0=st["level0"],
             level1_rate=round(st["level1"] / denom, 4) if denom else 0,
             categories={k: st[k] for k in CATS},
             spec_empty_with_digits=spec_in_name,
             spec_in_name_rate=round(spec_in_name / denom, 4) if denom else 0)
stats["口径"] = "v4 = v3 + 过滤 usable=0/UNKNOWN + 代表行优先 usable=1；池侧新增 source_id/source_line"
stats["过滤条件"] = ["ifnull(usable,1)=1", "ifnull(price_scope,'')<>'UNKNOWN'"]
json.dump(stats, open(os.path.join(OUT, "level_stats_v4.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)

# ---------------- v2 → v3 登记
v2st = json.load(open(os.path.join(OUT, "level_stats_v2.json"), encoding="utf-8"))
v2p = os.path.join(OUT, "pool_level_map_v2.csv")
v2fam = defaultdict(Counter)
if os.path.exists(v2p):
    for r in csv.DictReader(open(v2p, encoding="utf-8-sig")):
        v2fam[r["family"]]["lv" + r["level"]] += 1
        v2fam[r["family"]]["rows"] += 1
lines = ["# 池匹配 v2 → v3 作废与替换登记（2026-11-11）", "",
         "**v2 作废原因**：`lcs_ratio` 归族后同族 canonical 恒等 → LCS 恒 1.0；且只比 name，",
         "池内「规格塞 name、spec 为空」的行被判「信息价确无此项」。v2 的 level 分布不得再引用。", "",
         "## 四列对照（含非材料项，分母已剔除）", "",
         "| 口径 | v2（作废） | v3（现行） | 差 |", "|---|---|---|---|",
         "| level1 | %d | %d | %+d |" % (v2st.get("level1", 0), stats["level1"], stats["level1"] - v2st.get("level1", 0)),
         "| level3 | %d | %d | %+d |" % (v2st.get("level3", 0), stats["level3"], stats["level3"] - v2st.get("level3", 0)),
         "| level0 | %d | %d | %+d |" % (v2st.get("level0", 0), stats["level0"], stats["level0"] - v2st.get("level0", 0)),
         "| 非材料项（新列，剔出分母） | — | %d | — |" % stats["non_material"],
         "| 分母 | %d | %d | %+d |" % (v2st.get("total", 0), stats["denominator"], stats["denominator"] - v2st.get("total", 0)), "",
         "v3 level1 占分母 **%.1f%%**；「规格为空但名称含数字」行 **%d（%.1f%%）**，"
         % (stats["level1_rate"] * 100, stats["spec_empty_with_digits"], stats["spec_in_name_rate"] * 100),
         "说明池内规格字段需要一次清洗。", "",
         "## 归因七类", "", "| 类别 | 行数 |", "|---|---|"]
for k in CATS:
    lines.append("| %s | %d |" % (k, stats["categories"][k]))
lines += ["", "## 逐族 level1（前 20）", "", "| 族 | 行数 | v3 level1 |", "|---|---|---|"]
for fam, c in sorted(fam_stat.items(), key=lambda kv: -kv[1]["lv1"])[:20]:
    lines.append("| %s | %d | %d |" % (fam, c["rows"], c["lv1"]))
open(os.path.join(OUT, "v2_to_v3_替换登记.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
print(json.dumps(stats, ensure_ascii=False, indent=1))
print("-> pool_level_map_v3.csv / level_stats_v3.json / v2_to_v3_替换登记.md")
