# -*- coding: utf-8 -*-
"""全量自检 v2：把「规则问题」与「数据问题」分两栏，闸门只看数据问题。
  规则问题（可修，不算数据错）：单位白名单过窄/复合单位未识别、校验器取格并词
  数据问题（必须处置）：序号错列、名称错列、价格超分布、价格非正/非数字、孤立错误行
单位处理：复合单位按「元/m³→m³、kg/m→kg、t/d→t」归到基础量纲；归不了的标「复合单位·不可归一」，
          unit_norm=NULL，不进离群比较与可比值统计。
输出：_gate/全量自检v2.md + 清单 csv（分规则/数据两栏）
"""
import csv, os, re, sqlite3, sys
from collections import Counter, defaultdict
sys.path.insert(0, os.path.join(r"D:\dsh\计价软件", "tools", "info_price"))
sys.stdout.reconfigure(encoding="utf-8")
import thesaurus as T

WS = r"D:\dsh\计价软件"
DB = os.path.join(WS, "out", "信息价", "info_price.sqlite")
GATE = os.path.join(WS, "out", "信息价", "_gate")
BASE_UNITS = {"t", "kg", "m", "m2", "m3", "l", "个", "只", "套", "块", "千块", "米", "吨", "张", "组", "桶", "卷", "台班"}
NUM = re.compile(r"^\d+(?:\.\d+)?$")
CJK = re.compile(r"[\u4e00-\u9fa5]")
DIM = {"t": ("质量", 1000.0), "kg": ("质量", 1.0), "m3": ("体积", 1.0), "l": ("体积", 0.001),
       "m2": ("面积", 1.0), "m": ("长度", 1.0), "千块": ("个数", 1000.0)}
# 允许无中文的名称名单（纯型号/代号，人工登记）
ALLOW_NO_CJK = set()


def norm_unit_ext(u):
    s = T.norm_unit(u)
    if not s:
        return ""
    if s.startswith("元/"):
        s = s[2:]
    if "/" in s:
        s = s.split("/")[0]
    if ".天" in s:
        s = s.split(".天")[0]
    return s


def pct(v, p):
    i = min(len(v) - 1, max(0, int(round(len(v) * p)) - 1))
    return v[i]


con = sqlite3.connect("file:" + DB + "?mode=ro", uri=True)
cur = con.cursor()
rows = cur.execute("""select id, period, page, seq, name, ifnull(spec,''), ifnull(unit,''), price
                      from info_price""").fetchall()
groups = defaultdict(list)
for rid, per, pg, seq, name, spec, unit, price in rows:
    nu = norm_unit_ext(unit)
    if price and price > 0 and nu in DIM:
        fam = T.info_family_of(name, spec, unit)
        d, k = DIM[nu]
        groups[(fam, d)].append(price * k)
bounds = {}
for g, vals in groups.items():
    if len(vals) >= 5:
        v = sorted(vals)
        bounds[g] = (pct(v, 0.01), pct(v, 0.99))

rule_issue, data_issue = Counter(), Counter()
bad_rows = []
price_out = set()
for rid, per, pg, seq, name, spec, unit, price in rows:
    nu = norm_unit_ext(unit)
    r_why, d_why = [], []
    if nu not in BASE_UNITS:
        r_why.append("复合单位不可归一" if nu else "单位缺失")
    if not NUM.fullmatch((seq or "").strip()):
        d_why.append("序号非纯数字")
    if not CJK.search(name or ""):
        if len(name or "") > 20 or sum(c.isdigit() for c in (name or "")) >= 6:
            d_why.append("名称疑似错列(name_suspect)")
        elif (name or "") not in ALLOW_NO_CJK:
            r_why.append("名称无中文·待登记")
    if price is None or price <= 0:
        d_why.append("价格非正数")
    else:
        if nu in DIM:
            fam = T.info_family_of(name, spec, unit)
            d0, k = DIM[nu]
            b = bounds.get((fam, d0))
            if b and not (b[0] <= price * k <= b[1]):
                d_why.append("价格超出同族P1-P99")
                price_out.add(rid)
    for w in r_why:
        rule_issue[w] += 1
    for w in d_why:
        data_issue[w] += 1
    if r_why or d_why:
        bad_rows.append((per, pg, seq, name, spec, unit, price, "|".join(r_why), "|".join(d_why)))

rule_rows = sum(1 for x in bad_rows if x[7])
data_rows = sum(1 for x in bad_rows if x[8])
print("全量 %d 行" % len(rows))
print("规则问题行 %d（%.2f%%）" % (rule_rows, 100.0 * rule_rows / len(rows)))
print("数据问题行 %d（%.2f%%）——闸门 0.5%% -> %s"
      % (data_rows, 100.0 * data_rows / len(rows), "PASS" if data_rows <= 0.005 * len(rows) else "FAIL"))
print("规则问题分类：", dict(rule_issue))
print("数据问题分类：", dict(data_issue))
# 去重：价格超分布 ∩ PENDING_50X
pend = {r[0] for r in cur.execute("select id from info_price where suspect_flag='PENDING_50X'")}
print("价格超分布 %d 行；PENDING_50X %d 行；交集 %d；去重唯一 %d 行"
      % (len(price_out), len(pend), len(price_out & pend), len(price_out | pend)))
lines = ["# 全量自检 v2（规则问题 / 数据问题 分栏）", "",
         "| 栏 | 行数 | 占全量 | 闸门 |", "|---|---|---|---|",
         "| 规则问题（可修） | %d | %.2f%% | 不计入闸门 |" % (rule_rows, 100.0 * rule_rows / len(rows)),
         "| **数据问题（须处置）** | **%d** | **%.2f%%** | **≤0.5%% → %s** |"
         % (data_rows, 100.0 * data_rows / len(rows), "PASS" if data_rows <= 0.005 * len(rows) else "FAIL"),
         "", "## 规则问题分类", "", "| 原因 | 行数 |", "|---|---|"]
for k, v in rule_issue.most_common():
    lines.append("| %s | %d |" % (k, v))
lines += ["", "## 数据问题分类", "", "| 原因 | 行数 |", "|---|---|"]
for k, v in data_issue.most_common():
    lines.append("| %s | %d |" % (k, v))
lines += ["", "价格异常去重：超分布 %d ∪ PENDING_50X %d = **%d 唯一行**（交集 %d）"
          % (len(price_out), len(pend), len(price_out | pend), len(price_out & pend))]
open(os.path.join(GATE, "全量自检v2.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
with open(os.path.join(GATE, "全量自检v2_清单.csv"), "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["period", "page", "seq", "name", "spec", "unit", "price", "规则问题", "数据问题"])
    w.writerows(bad_rows)
print("-> _gate/全量自检v2.md / 全量自检v2_清单.csv")
con.close()
