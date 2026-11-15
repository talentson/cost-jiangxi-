# -*- coding: utf-8 -*-
"""全量自检（不靠抽样）：对 info_price 每一行做五条机检，出按原因分类的出错清单。
  ① 序号纯数字   ② 名称含中文   ③ 单位命中白名单   ④ 价格纯数字且>0
  ⑤ 价格落在同族同量纲分布的 P1–P99 内（单位归一到可比基准后）
输出：_gate/全量列位自检_汇总.md + _gate/全量列位自检_清单.csv
说明：列级两条（一列一价、按块 id 判重）需扫 PDF，另由列位抽检/校验器承担；
      本脚本是**行级结构+分布**的全量机检，覆盖 27 万行。
"""
import os, re, sqlite3, sys
from collections import Counter, defaultdict
sys.path.insert(0, os.path.join(r"D:\dsh\计价软件", "tools", "info_price"))
sys.stdout.reconfigure(encoding="utf-8")
import thesaurus as T

WS = r"D:\dsh\计价软件"
DB = os.path.join(WS, "out", "信息价", "info_price.sqlite")
GATE = os.path.join(WS, "out", "信息价", "_gate")
UNIT_OK = {"t", "kg", "m", "m2", "m3", "l", "个", "只", "套", "块", "千块", "米", "吨", "张", "组", "桶", "卷", "台班"}
NUM = re.compile(r"^\d+(?:\.\d+)?$")
CJK = re.compile(r"[\u4e00-\u9fa5]")
DIM = {"t": ("质量", 1000.0), "kg": ("质量", 1.0), "m3": ("体积", 1.0), "l": ("体积", 0.001),
       "m2": ("面积", 1.0), "m": ("长度", 1.0), "千块": ("个数", 1000.0)}


def dim(unit):
    u = T.norm_unit(unit)
    return DIM.get(u, (u or "其他", 1.0))


def pct(v, p):
    i = min(len(v) - 1, max(0, int(round(len(v) * p)) - 1))
    return v[i]


con = sqlite3.connect("file:" + DB + "?mode=ro", uri=True)
cur = con.cursor()
rows = cur.execute("""select id, period, page, seq, name, ifnull(spec,''), ifnull(unit,''), price
                      from info_price""").fetchall()
print("全量行 %d" % len(rows))
groups = defaultdict(list)
for rid, per, pg, seq, name, spec, unit, price in rows:
    if price and price > 0:
        fam = T.info_family_of(name, spec, unit)
        d, k = dim(unit)
        groups[(fam, d)].append(price * k)
bounds = {}
for g, vals in groups.items():
    if len(vals) < 5:
        continue
    v = sorted(vals)
    bounds[g] = (pct(v, 0.01), pct(v, 0.99))
bad = []
for rid, per, pg, seq, name, spec, unit, price in rows:
    why = []
    if not NUM.fullmatch((seq or "").strip()):
        why.append("序号非纯数字")
    if not CJK.search(name or ""):
        why.append("名称无中文")
    if T.norm_unit(unit) not in UNIT_OK:
        why.append("单位不在白名单")
    if price is None or price <= 0:
        why.append("价格非正数")
    elif not NUM.fullmatch(("%g" % price)):
        why.append("价格非纯数字")
    else:
        fam = T.info_family_of(name, spec, unit)
        d, k = dim(unit)
        b = bounds.get((fam, d))
        if b and not (b[0] <= price * k <= b[1]):
            why.append("价格超出同族P1-P99")
    if why:
        bad.append((per, pg, seq, name, spec, unit, price, "|".join(why)))
print("出错行 %d（%.2f%%）" % (len(bad), 100.0 * len(bad) / len(rows)))
c = Counter()
for x in bad:
    for w in x[7].split("|"):
        c[w] += 1
lines = ["# 全量列位/结构自检（行级，27 万行全跑）", "",
         "| 项 | 数 |", "|---|---|", "| 全量行 | %d |" % len(rows),
         "| 出错行 | %d |" % len(bad), "| 出错率 | %.3f%% |" % (100.0 * len(bad) / len(rows)),
         "| 过线（≤0.5%%） | %s |" % ("PASS" if len(bad) <= 0.005 * len(rows) else "FAIL"),
         "", "## 按原因分类", "", "| 原因 | 行数 |", "|---|---|"]
for k, v in c.most_common():
    lines.append("| %s | %d |" % (k, v))
open(os.path.join(GATE, "全量列位自检_汇总.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
with open(os.path.join(GATE, "全量列位自检_清单.csv"), "w", encoding="utf-8-sig", newline="") as fh:
    import csv
    w = csv.writer(fh)
    w.writerow(["period", "page", "seq", "name", "spec", "unit", "price", "原因"])
    w.writerows(bad)
print("\n".join(lines[4:10]))
for k, v in c.most_common():
    print("  %-22s %d" % (k, v))
print("-> _gate/全量列位自检_汇总.md / _清单.csv")
con.close()
