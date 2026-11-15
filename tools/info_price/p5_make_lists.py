# -*- coding: utf-8 -*-
"""按 Chief 口径出两份清单：
  ① P5_2021-06_单位候选.csv —— 只放 hard_error 仅含 H3 的 55 行，带 修法(填缺|对调|待定)
  ② P5_单位分歧.csv          —— 带内单位与库内单位不一致的行
"""
import csv, os, re, sqlite3, sys
from collections import Counter
sys.path.insert(0, r"D:\dsh\计价软件\tools\info_price")
sys.stdout.reconfigure(encoding="utf-8")
from gate_units import unit_ok

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
PILOT = os.path.join(GATE, "p5_pilot_202106_v2.csv")
con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
db = {r["id"]: dict(r) for r in con.execute("""select id,page,seq,name,ifnull(spec,'') spec,
        ifnull(unit,'') unit,price,hard_error,ifnull(unit_norm,'') un from info_price""")}
con.close()

RE_UNITISH = re.compile(r"^(m3|m2|m|t|kg|l|个|套|块|千块|张|根|樘|吨|米)([（(]|$)", re.I)
recs = [r for r in csv.DictReader(open(PILOT, encoding="utf-8-sig")) if r["判定"].startswith("可回填")]

cand, gap = [], []
for r in recs:
    d = db.get(int(r["id"]))
    if not d:
        continue
    he = d["hard_error"] or ""
    only_h3 = ("H3" in he) and not ("H1_" in he or "H2_" in he)
    got = r["带内单位"].strip()
    ok_got, un_got, _ = unit_ok(got)
    u = (d["unit"] or "").strip()
    sp = (d["spec"] or "").strip()
    # 分歧清单覆盖全部 93 行（含 38 行价格缺陷），只要两边都有可识别单位且不等
    ok_u, un_u, _ = unit_ok(u) if u else (False, "", "")
    if ok_u and un_got and un_u != un_got:
        gap.append(dict(id=d["id"], 页=d["page"], 名称=d["name"], 规格=sp, 库内unit=u,
                        库内unit_norm=un_u, 带内值=got, 带内unit_norm=un_got,
                        硬错误码=he, 回图结论="未回图"))
    if not only_h3:
        continue                      # 38 行价格缺陷，不进单位候选
    if not u or u in {"/", "-", "—"}:
        fix, why = "填缺", "单位列空，带内取到 %s" % got
    elif (not unit_ok(u)[0]) and (unit_ok(sp)[0] or RE_UNITISH.match(sp)):
        fix, why = "对调", "库内 unit=%r 似规格、spec=%r 似单位" % (u, sp)
    elif unit_ok(u)[0] and unit_ok(u)[1] != un_got:
        fix, why = "待定", "库内已有序单位 %r，带内 %r 不一致" % (u, got)
    else:
        fix, why = "待定", "库内 unit=%r / spec=%r，无明确修法" % (u, sp)
    cand.append(dict(id=d["id"], 页=d["page"], 名称=d["name"], 规格=sp, 库内unit=u,
                     库内spec=sp, 带内单位=got, 修法=fix, 判据=why))

with open(os.path.join(GATE, "P5_2021-06_单位候选.csv"), "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=["id", "页", "名称", "规格", "库内unit", "库内spec", "带内单位", "修法", "判据"])
    w.writeheader(); w.writerows(cand)
with open(os.path.join(GATE, "P5_单位分歧.csv"), "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=["id", "页", "名称", "规格", "库内unit", "库内unit_norm",
                                       "带内值", "带内unit_norm", "硬错误码", "回图结论"])
    w.writeheader(); w.writerows(gap)

print("单位候选 %d 行（只含 H3）；修法分布 %s" % (len(cand), dict(Counter(x["修法"] for x in cand))))
print("分歧 %d 行（带内 ≠ 库内有序单位）" % len(gap))
print("\n候选样例 5：")
for x in cand[:5]:
    print("   %s p%-4s %-16s 库内%-6r 带内%-5r %s" % (x["id"], x["页"], x["名称"][:16], x["库内unit"], x["带内单位"], x["修法"]))
print("\n分歧样例 5：")
for x in gap[:5]:
    print("   %s p%-4s %-16s 库内%-6r(%s) 带内%-5r(%s)" % (x["id"], x["页"], x["名称"][:16],
          x["库内unit"], x["库内unit_norm"], x["带内值"], x["带内unit_norm"]))
print("-> _gate/P5_2021-06_单位候选.csv、P5_单位分歧.csv")
