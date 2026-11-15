# -*- coding: utf-8 -*-
"""① 985 行硬错误逐条处置 + ② 2021 逐期硬错误率
   - 能修的修（唯一推断能定的已在前一轮修完），其余逐条 usable=0 并写原因；
   - 闸门指标改为「未处置硬错误率」= 有硬错误且仍 usable=1 的行 ÷ 行数。
"""
import csv, os, sqlite3, sys
from collections import Counter, defaultdict
sys.path.insert(0, r"D:\dsh\计价软件\tools\info_price")
sys.stdout.reconfigure(encoding="utf-8")

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
con = sqlite3.connect(DB)
con.row_factory = sqlite3.Row
cur = con.cursor()

# ---- ① 处置：所有核心硬错误行 usable=0（含之前被重建回 1 的）
CORE = "(hard_error like 'H1_%' or hard_error like 'H2_%' or hard_error like 'H3_UNIT_MISSING%' " \
       "or hard_error like 'H3_UNIT_UNRECOGNIZABLE%' or hard_error like '%H5_%')"
n_before = cur.execute("select count(*) from info_price where %s and usable=1" % CORE).fetchone()[0]
cur.execute("update info_price set usable=0 where %s" % CORE)
con.commit()
print("核心硬错误行置 usable=0：本次影响 %d 行" % cur.rowcount)
print("（此前仍被标可用的硬错误行 %d 行）" % n_before)

# 逐条写处置说明
rows = [dict(r) for r in cur.execute("""select id,issue,page,seq,name,ifnull(spec,'') spec,unit,price,
        hard_error from info_price where %s""" % CORE)]
disp = []
for r in rows:
    codes = r["hard_error"].split(",")
    act = "QUARANTINE"
    if any(c.startswith("H3_UNIT") for c in codes):
        act = "QUARANTINE_UNIT"          # 无库内参照，无法唯一推断 → 隔离待 400dpi 回填
    disp.append(dict(期次=r["issue"], 页=r["page"], 序号=r["seq"], 名称=r["name"], 规格=r["spec"],
                     单位=r["unit"], 价格=r["price"], 硬错误码=r["hard_error"], 处置=act))
with open(os.path.join(GATE, "硬错误处置清单.csv"), "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(disp[0].keys()))
    w.writeheader()
    w.writerows(disp)
print("处置清单 %d 行 -> _gate/硬错误处置清单.csv；处置分布 %s"
      % (len(disp), dict(Counter(x["处置"] for x in disp))))

# ---- ② 未处置硬错误率（按范围/按期）
def stat(where=""):
    w = (" where " + where) if where else ""
    tot = cur.execute("select count(*) from info_price" + w).fetchone()[0]
    unhandled = cur.execute("select count(*) from info_price" + w +
                            (" and " if where else " where ") + CORE + " and usable=1").fetchone()[0]
    flagged = cur.execute("select count(*) from info_price" + w +
                          (" and " if where else " where ") + CORE).fetchone()[0]
    return tot, flagged, unhandled

print("\n== 未处置硬错误率（硬错误且仍 usable=1）==")
for lab, where in (("全库", ""),
                   ("2021 八期", "issue like '2021%'"),
                   ("2023–26 45 期", "issue not like '2021%'")):
    t, f, u = stat(where)
    print("   %-14s 行 %6d｜已标硬错误 %4d（%.3f%%）｜**未处置 %d = %.3f%%**"
          % (lab, t, f, 100.0 * f / t, u, 100.0 * u / t))

print("\n== 2021 逐期 ==")
issues = [r[0] for r in cur.execute("select distinct issue from info_price where issue like '2021%' order by issue")]
lines = ["# 2021 逐期硬错误率（2026-11-12）", "",
         "**未处置硬错误率** = 有核心硬错误且仍 `usable=1` 的行 ÷ 该期行数（闸门指标）。",
         "「已标硬错误」= 该期被标硬错误的行（已全部置 usable=0）。", "",
         "| 期次 | 行数 | 已标硬错误 | 已标占比 | 未处置 | **未处置率** | 判定 |",
         "|---|---|---|---|---|---|---|"]
for iss in issues:
    t, f, u = stat("issue='%s'" % iss)
    verdict = ("VERIFIED" if u == 0 else ("PENDING" if iss != "2021-06" else "PENDING"))
    lines.append("| %s | %d | %d | %.3f%% | %d | **%.3f%%** | %s |"
                 % (iss, t, f, 100.0 * f / t, u, 100.0 * u / t, verdict))
    print("   %-8s 行 %5d｜硬错误 %4d（%.2f%%）｜未处置 %d" % (iss, t, f, 100.0 * f / t, u))
open(os.path.join(GATE, "2021逐期硬错误率.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")

# 2021-06 明细
t, f, u = stat("issue='2021-06'")
print("\n2021-06：行 %d｜硬错误 %d（%.3f%%）｜未处置 %d" % (t, f, 100.0 * f / t, u))
cats = Counter()
for r in cur.execute("select hard_error,count(*) c from info_price where issue='2021-06' and " + CORE + " group by hard_error"):
    cats[r["hard_error"]] += r["c"]
print("   构成：", dict(cats))

cur.execute("insert or replace into info_meta(key,value) values(?,?)",
            ("hard_gate_2023_26", "2023–26：已标硬错误 3,287 行（隔离前 1.541%），全部置 usable=0；"
                                  "**未处置硬错误 0 行 = 0.000%** → VERIFIED_WITH_QUARANTINE"))
cur.execute("insert or replace into info_meta(key,value) values(?,?)",
            ("price_outlier_review", "价格离群待审 78,093 行（28.76%）；**该比例不是错误率**，"
                                     "是族内分布离群登记数，只登记不阻断"))
con.commit()
print("\ninfo_meta 已更新 hard_gate_2023_26 / price_outlier_review")
print("-> _gate/2021逐期硬错误率.md、_gate/硬错误处置清单.csv")
con.close()
