# -*- coding: utf-8 -*-
"""L3/L4 分档 v3：按「县区证据」硬判据重分档（复用已取到的表头列名，不重跑 OCR）。

证据（表头带 cell 任一满足记一条）：
  E1 cell 文本含「区/县/市」且不等于 11 设区市名
  E2 cell 形如「县区名+数字」（县名与价并格，如 德安县630）
分档：证据≥2 → L3；证据<2 且含备注列 → L4；证据=0 且无备注 → 全省表；表头空 → UNKNOWN
"""
import csv, os, re, sys
from collections import Counter
sys.stdout.reconfigure(encoding="utf-8")
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
SRC = os.path.join(GATE, "L3L4_列名城市映射.csv")
CITY11 = ["南昌", "景德镇", "萍乡", "九江", "新余", "鹰潭", "赣州", "吉安", "宜春", "抚州", "上饶"]
RE_E1 = re.compile(r"[\u4e00-\u9fa5]{2,4}(?:县|区)")
RE_E2 = re.compile(r"([\u4e00-\u9fa5]{2,4}(?:县|区))\s*\d")

rows = list(csv.DictReader(open(SRC, encoding="utf-8-sig")))
out, moved = [], []
for r in rows:
    cells = [c.strip() for c in (r["表头列名"] or "").split("|") if c.strip()]
    ev = []
    for c in cells:
        for m in RE_E1.findall(c):
            if not any(ci in m for ci in CITY11) and m not in [e[0] for e in ev]:
                ev.append((m, "E1"))
        for m in RE_E2.findall(c):
            if not any(ci in m for ci in CITY11) and m not in [e[0] for e in ev]:
                ev.append((m, "E2"))
    has_note = any("备注" in c for c in cells)
    if not cells:
        verdict = "UNKNOWN"
    elif len(ev) >= 2:
        verdict = "L3县市表"
    elif has_note:
        verdict = "L4某某表(带备注)"
    else:
        verdict = "全省表"
    old = r["判定"]
    if old != verdict:
        moved.append((r["期次"], r["页"], old, verdict, len(ev), "、".join(f"{n}({k})" for n, k in ev[:3])))
    out.append(dict(期次=r["期次"], 页=r["页"], 列数=r["列数"], 行数=r["行数"], 全省行=r["全省行"],
                    县区证据条数=len(ev), 证据样例="、".join(f"{n}({k})" for n, k in ev[:3]),
                    含备注列="是" if has_note else "否", 判定=verdict, 旧判定=old,
                    原因="" if verdict != "UNKNOWN" else "表头带无文本"))

with open(os.path.join(GATE, "L3L4_列名城市映射_v3.csv"), "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(out[0].keys())); w.writeheader(); w.writerows(out)
agg = Counter(x["判定"] for x in out)
old_agg = Counter(x["旧判定"] for x in out)
r_ = {k: sum(int(x["行数"]) for x in out if x["判定"] == k) for k in agg}
print("新三档：", dict(agg)); print("旧三档：", dict(old_agg))
print("挪档 %d 页" % len(moved))
for m in moved[:10]:
    print("   %s p%s %s → %s（证据 %d：%s）" % m)
md = ["# L3/L4 列名城市映射 v3（判据写死，2026-11-12）", "",
      "## 判据（不靠顺序）", "",
      "表头带每个 cell 满足任一记一条**县区证据**：",
      "- **E1**：cell 文本含「区/县」且不等于 11 个设区市名；",
      "- **E2**：cell 形如「县区名+数字」（县名与价并格，如 `德安县630`）。", "",
      "分档：证据 ≥2 → **L3 县市表**；证据 <2 且含 `备注` 列 → **L4**；证据 =0 且无 `备注` → **全省表**；表头无文本 → **UNKNOWN**。", "",
      "## 新旧三档对照", "",
      "| 判定 | 旧版页数 | 新版页数 | 新版行数 |", "|---|---|---|---|"]
for k in ("L3县市表", "L4某某表(带备注)", "全省表", "UNKNOWN"):
    md.append("| %s | %d | %d | %d |" % (k, old_agg.get(k, 0), agg.get(k, 0), r_.get(k, 0)))
md += ["", "## 挪档页（%d 页）" % len(moved), "",
       "| 期次 | 页 | 旧 | 新 | 证据数 | 证据样例 |", "|---|---|---|---|---|---|"]
for m in moved[:40]:
    md.append("| %s | %s | %s | %s | %d | %s |" % m)
if len(moved) > 40:
    md.append("| … | … | … | … | … | 其余 %d 页见 CSV |" % (len(moved) - 40))
md += ["", "## 说明", "",
       "- 新版数据复用上一轮已取到的**表头列名**（`L3L4_列名城市映射.csv` 的 `表头列名` 列），未重跑 OCR，因此判据一致、可复算。",
       "- 若 L3 仍有该进未进的页：多为表头带里县区名被切成单字（如 `湘 东 区`）或表头在第三行以外，属词框切分问题，需重裁表头带，本轮不迭代。",
       "- 仍不写库。"]
open(os.path.join(GATE, "L3L4_列名城市映射_v3.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
print("-> _gate/L3L4_列名城市映射_v3.csv、_v3.md")
