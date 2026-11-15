# -*- coding: utf-8 -*-
"""竖版表补入前后对照：逐期 行数 / 去重行数 / 景德镇行数 / 11 市行数。
输入：旧 CSV 目录 out\\信息价\\csv、新目录 csv_v2（按 期号 匹配）
输出：out\\信息价\\_gate\\竖版补入前后对照.md + .csv
"""
import csv, glob, os, sys
from collections import Counter
sys.stdout.reconfigure(encoding="utf-8")
WS = r"D:\dsh\计价软件"
OLD = os.path.join(WS, "out", "信息价", "csv")
NEW = os.path.join(WS, "out", "信息价", "csv_v2")
GATE = os.path.join(WS, "out", "信息价", "_gate")


def stat(path):
    rows = list(csv.DictReader(open(path, encoding="utf-8-sig")))
    dedup = {(r.get("材料名称", ""), r.get("规格型号", ""), r.get("单位", ""), r.get("城市", "")) for r in rows}
    jdz = sum(1 for r in rows if (r.get("城市") or "").startswith("景德镇"))
    return len(rows), len(dedup), jdz


lines = ["# 竖版分市表补入前后对照（2023–2026）", "",
         "> 旧数 **132,590 行** 标 `PRE_VERTICAL_LAYOUT`，作废；竖版（p21+ 单市表）过去整段未解析。", "",
         "| 期号 | 旧行数 | 新行数 | 增 | 旧去重 | 新去重 | 旧景德镇 | 新景德镇 |", "|---|---|---|---|---|---|---|---|"]
tot = [0, 0, 0, 0, 0, 0]
out = []
for p in sorted(glob.glob(os.path.join(NEW, "*.csv"))):
    issue = os.path.basename(p)[:-4]
    oldp = os.path.join(OLD, issue + ".csv")
    if not os.path.exists(oldp):
        continue
    o = stat(oldp); n = stat(p)
    lines.append("| %s | %d | %d | %+d | %d | %d | %d | %d |" % (issue[:22], o[0], n[0], n[0]-o[0], o[1], n[1], o[2], n[2]))
    out.append((issue, *o, *n))
    for i in range(3):
        tot[i] += o[i]; tot[i+3] += n[i]
lines.append("| **合计** | **%d** | **%d** | **%+d** | **%d** | **%d** | **%d** | **%d** |"
             % (tot[0], tot[3], tot[3]-tot[0], tot[1], tot[4], tot[2], tot[5]))
os.makedirs(GATE, exist_ok=True)
open(os.path.join(GATE, "竖版补入前后对照.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
with open(os.path.join(GATE, "竖版补入前后对照.csv"), "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["issue", "old_rows", "old_dedup", "old_jdz", "new_rows", "new_dedup", "new_jdz"])
    w.writerows(out)
print("\n".join(lines[-3:]))
print("-> _gate/竖版补入前后对照.md/.csv")
