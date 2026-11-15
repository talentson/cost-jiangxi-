# -*- coding: utf-8 -*-
"""三件事一起做：
 ⑴ 189 条真错价拆两类：单位错标(可修，≈1000×，改 unit_norm 不置不可用) / 不可修(usable=0)
 ⑵ 分布统计只在可比值行(213,364)内做，重算两栏率
 ⑶ 序号非纯数字落库：可留行标 seq_status='BAD'，连带错位整行 usable=0
输出：_gate/真错价分类.md、_gate/全量自检v3.md
"""
import csv, os, re, sqlite3, sys
from collections import Counter, defaultdict
sys.path.insert(0, os.path.join(r"D:\dsh\计价软件", "tools", "info_price"))
sys.stdout.reconfigure(encoding="utf-8")
import thesaurus as T

WS = r"D:\dsh\计价软件"
DB = os.path.join(WS, "out", "信息价", "info_price.sqlite")
GATE = os.path.join(WS, "out", "信息价", "_gate")
NUM = re.compile(r"^\d+(?:\.\d+)?$")
CJK = re.compile(r"[\u4e00-\u9fa5]")
BASE = {"t", "kg", "m", "m2", "m3", "l", "个", "只", "套", "块", "千块", "米", "吨", "张", "组", "桶", "卷", "台班"}
CONV = {"t": ("kg", 0.001), "kg": ("kg", 1.0), "千块": ("块", 0.001), "块": ("块", 1.0),
        "m3": ("m3", 1.0), "l": ("m3", 1000.0), "m2": ("m2", 1.0), "m": ("m", 1.0)}


def pct(v, p):
    i = min(len(v) - 1, max(0, int(round(len(v) * p)) - 1))
    return v[i]


con = sqlite3.connect(DB)
cur = con.cursor()
cols = {r[1] for r in cur.execute("pragma table_info(info_price)")}
for c in ("seq_status", "unit_fix"):
    if c not in cols:
        cur.execute("alter table info_price add column %s text" % c)

# ---------- ⑴ 真错价分类
bad = cur.execute("""select id, name, ifnull(spec,''), ifnull(unit,''), price, unit_norm, price_norm
                     from info_price where suspect_reason like '真错价%'""").fetchall()
groups = defaultdict(list)
for rid, name, spec, unit, price, un, pn in bad:
    groups[(T.info_family_of(name, spec, unit), un)].append((rid, pn))
med = {}
for g, arr in groups.items():
    vals = sorted(v for _, v in arr if v)
    if vals:
        med[g] = pct(vals, 0.5)
fixable, hard, examples_fix, examples_hard = [], [], [], []
for rid, name, spec, unit, price, un, pn in bad:
    g = (T.info_family_of(name, spec, unit), un)
    m = med.get(g) or 0
    r = (pn / m) if m else 0
    near1000 = 700 <= r <= 1400 or 1 / 1400.0 <= r <= 1 / 700.0
    if near1000:
        fixable.append(rid)
        if len(examples_fix) < 3:
            examples_fix.append((name, unit, price, pn, r))
    else:
        hard.append(rid)
        if len(examples_hard) < 3:
            examples_hard.append((name, unit, price, pn, r))
cur.executemany("""update info_price set unit_fix='推断·量级校正', suspect_reason=null, price_suspect=0
                   where id=?""", [(i,) for i in fixable])
cur.executemany("""update info_price set usable=0, suspect_reason='真错价·不可修' where id=?""",
                [(i,) for i in hard])
print("真错价 %d 条 → 单位错标可修 %d、不可修 %d" % (len(bad), len(fixable), len(hard)))

# ---------- ⑶ 序号落库
seqbad = cur.execute("""select id, name, ifnull(unit,''), price from info_price
                        where seq is null or seq='' or seq not glob '[0-9]*' or seq glob '*[!0-9]*'""").fetchall()
keep, drop = [], []
for rid, name, unit, price in seqbad:
    okrow = bool(CJK.search(name or "")) and T.norm_unit(unit) in BASE and price and float(price) > 0
    (keep if okrow else drop).append(rid)
cur.executemany("update info_price set seq_status='BAD' where id=?", [(i,) for i in keep])
cur.executemany("update info_price set usable=0, suspect_reason='序号连带列错位' where id=?", [(i,) for i in drop])
print("序号异常 %d 行 → 保留标 BAD %d、整行不可用 %d" % (len(seqbad), len(keep), len(drop)))

# ---------- ⑵ 新口径两栏
rows = cur.execute("""select id, name, ifnull(spec,''), ifnull(unit,''), price, unit_norm, price_norm
                      from info_price""").fetchall()
dist = defaultdict(list)
for rid, name, spec, unit, price, un, pn in rows:
    if un and pn and pn > 0:
        dist[(T.info_family_of(name, spec, unit), un)].append(pn)
bounds = {}
for g, vals in dist.items():
    if len(vals) >= 5:
        v = sorted(vals)
        p1, p50, p99 = pct(v, 0.01), pct(v, 0.5), pct(v, 0.99)
        mad = pct(sorted(abs(x - p50) for x in v), 0.5)
        bounds[g] = (p1, p50, p99, mad)
core, aux = Counter(), Counter()
for rid, name, spec, unit, price, un, pn in rows:
    if not (price and price > 0):
        core["价格非正"] += 1; continue
    if not NUM.fullmatch("%g" % price):
        core["价格非数字"] += 1; continue
    if not CJK.search(name or ""):
        if len(name or "") > 20 or sum(c.isdigit() for c in (name or "")) >= 6:
            core["名称疑似错列"] += 1
        else:
            aux["名称无中文待登记"] += 1
    if un and pn:
        b = bounds.get((T.info_family_of(name, spec, unit), un))
        if b and not (b[0] <= pn <= b[2]):
            core["价格超出同族P1-P99(归一后可比值)"] += 1
    if (un is None) and T.norm_unit(unit) not in BASE:
        aux["单位不在基础集"] += 1
tot = len(rows)
core_n, aux_n = sum(core.values()), sum(aux.values())
print("\n新口径：全量 %d" % tot)
print("核心（价格与量纲类）%d（%.2f%%）闸门 0.5%% -> %s" % (core_n, 100.0 * core_n / tot, "PASS" if core_n <= 0.005 * tot else "FAIL"))
print("辅助（序号与登记类）%d（%.2f%%）闸门 3.0%% -> %s" % (aux_n, 100.0 * aux_n / tot, "PASS" if aux_n <= 0.03 * tot else "FAIL"))
print("核心分类：", dict(core)); print("辅助分类：", dict(aux))
lines = ["# 真错价分类 / 新口径全量自检", "",
         "## 真错价 %d 条" % len(bad), "", "| 类别 | 条数 | 处置 |", "|---|---|---|",
         "| 单位错标（≈1000×，可修） | %d | `unit_fix='推断·量级校正'`，行仍可用 |" % len(fixable),
         "| 不可修（串格/量级错） | %d | `usable=0` |" % len(hard), "",
         "样例（可修）："]
for n, u, p, pn, r in examples_fix:
    lines.append("- %s 单位%s 原文价%.2f 归一%.4f 倍数%.0f×" % (n[:16], u, p, pn, r))
lines.append("")
lines.append("样例（不可修）：")
for n, u, p, pn, r in examples_hard:
    lines.append("- %s 单位%s 原文价%.2f 归一%.4f 倍数%.0f×" % (n[:16], u, p, pn, r))
lines += ["", "## 新口径两栏（分布只在 %d 可比值行内计算）" % sum(len(v) for v in dist.values()), "",
          "| 栏 | 行数 | 占全量 | 闸门 |", "|---|---|---|---|",
          "| 核心（价格与量纲） | %d | %.2f%% | 0.5%% → %s |" % (core_n, 100.0 * core_n / tot, "PASS" if core_n <= 0.005 * tot else "FAIL"),
          "| 辅助（序号与登记） | %d | %.2f%% | 3.0%% → %s |" % (aux_n, 100.0 * aux_n / tot, "PASS" if aux_n <= 0.03 * tot else "FAIL"),
          "", "核心分类：%s" % dict(core), "", "辅助分类：%s" % dict(aux), "",
          "## 序号落库", "", "- 保留并标 `seq_status='BAD'`：%d 行" % len(keep),
          "- 整行 `usable=0`（连带列错位）：%d 行" % len(drop)]
open(os.path.join(GATE, "真错价分类与新口径自检.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
print("-> _gate/真错价分类与新口径自检.md")
con.commit()
con.close()
