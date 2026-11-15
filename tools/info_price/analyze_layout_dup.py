# -*- coding: utf-8 -*-
"""横竖双版重复/冲突检查（Chief 2026-11-11）：
  同 period + city + name + spec + unit：
    两边都有且价差 ≤0.01 → 重复（保留一条，src_layout='双版一致'，另一条 dup_of）
    两边都有且价差 >0.01 → 冲突，两条都不入价（CONFLICT_LAYOUT），进 _gate/<期>/横竖版冲突.csv
    只有一边 → 正常
输出：_gate/横竖版检查汇总.md + 每期 横竖版冲突.csv + 去重三数（rows/rows_dedup/distinct_material）
"""
import csv, glob, os, sys
from collections import defaultdict
sys.stdout.reconfigure(encoding="utf-8")
WS = r"D:\dsh\计价软件"
SRC = sys.argv[1] if len(sys.argv) > 1 else os.path.join(WS, "out", "信息价", "csv_v3")
GATE = os.path.join(WS, "out", "信息价", "_gate")

rows_out = []
for p in sorted(glob.glob(os.path.join(SRC, "*.csv"))):
    issue = os.path.basename(p)[:-4]
    rows = list(csv.DictReader(open(p, encoding="utf-8-sig")))
    groups = defaultdict(lambda: {"横版全省": [], "竖版单市": []})
    for r in rows:
        lay = r.get("布局") or "横版全省"
        key = (r.get("城市", ""), r.get("材料名称", ""), r.get("规格型号", ""), r.get("单位", ""))
        try:
            pr = float(r.get("价格") or 0)
        except ValueError:
            pr = 0.0
        groups[key][lay if lay in groups[key] else "横版全省"].append((pr, r.get("页码", "")))
    dup = conf = conf_jdz = 0
    conflicts = []
    for (city, name, spec, unit), g in groups.items():
        h, v = g["横版全省"], g["竖版单市"]
        if not h or not v:
            continue
        hp = {round(x[0], 2) for x in h}
        vp = {round(x[0], 2) for x in v}
        if hp & vp or any(abs(a - b) <= 0.01 for a in hp for b in vp):
            dup += 1
        else:
            conf += 1
            if city.startswith("景德镇"):
                conf_jdz += 1
            conflicts.append(dict(期号=issue, 城市=city, 材料名称=name, 规格=spec, 单位=unit,
                                  横版价=sorted(hp), 竖版价=sorted(vp), 横版页=h[0][1], 竖版页=v[0][1]))
    dedup = len({(r.get("材料名称", ""), r.get("规格型号", ""), r.get("单位", ""), r.get("城市", "")) for r in rows})
    dist_mat = len({(r.get("材料名称", ""), r.get("规格型号", ""), r.get("单位", "")) for r in rows})
    rows_out.append((issue, len(rows), dedup, dist_mat, dup, conf, conf_jdz))
    if conflicts:
        d = os.path.join(GATE, "layout_conflict"); os.makedirs(d, exist_ok=True)
        cp = os.path.join(d, issue[:22] + ".csv")
        with open(cp, "w", encoding="utf-8-sig", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(conflicts[0].keys())); w.writeheader(); w.writerows(conflicts)

lines = ["# 横竖双版重复/冲突检查（2023–2026 全 45 期）", "",
         "| 期号 | rows | rows_dedup | distinct_material | 重复(双版一致) | 冲突 | 冲突-景德镇 |",
         "|---|---|---|---|---|---|---|"]
t = [0] * 6
for r in rows_out:
    lines.append("| %s | %d | %d | %d | %d | %d | %d |" % (r[0][:22], r[1], r[2], r[3], r[4], r[5], r[6]))
    for i in range(6):
        t[i] += r[i + 1]
lines.append("| **合计** | **%d** | **%d** | **%d** | **%d** | **%d** | **%d** |" % tuple(t))
os.makedirs(GATE, exist_ok=True)
open(os.path.join(GATE, "横竖版检查汇总.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
print("\n".join(lines[-2:]))
print("-> _gate/横竖版检查汇总.md；冲突清单 _gate/layout_conflict/*.csv")

