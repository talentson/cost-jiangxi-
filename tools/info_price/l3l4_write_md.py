# -*- coding: utf-8 -*-
"""重写 L3L4 列名映射 md（据 CSV 实测数）。"""
import csv, os, sys
from collections import Counter
sys.stdout.reconfigure(encoding="utf-8")
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
rows = list(csv.DictReader(open(os.path.join(GATE, "L3L4_列名城市映射.csv"), encoding="utf-8-sig")))
agg = Counter(r["判定"] for r in rows)
r_ = {k: sum(int(x["行数"]) for x in rows if x["判定"] == k) for k in agg}
p_ = {k: sum(int(x["全省行"]) for x in rows if x["判定"] == k) for k in agg}
l3 = [r for r in rows if r["判定"] == "L3县市表"]
md = ["# L3/L4 列名城市映射（只读，2026-11-12）", "",
      "**方法**：取含 `全省` 行、且线格 ≥8 列的页，裁**表头带**（首 2–3 条横线之间）送 rapidocr，按 x 归列拼成列名，"
      "再用正则从列名里抽县区词（`XX县/XX区`，排除 11 设区市）。不碰页眉 OCR。", "",
      "## 三档结果", "",
      "| 判定 | 页数 | 行数 | 全省行 |", "|---|---|---|---|"]
for k in agg:
    md.append("| %s | %d | %d | %d |" % (k, agg[k], r_[k], p_[k]))
md += ["", "合计 %d 页 / %d 行 / 全省 %d 行。另有 %d 页含 `全省` 行但线格 <8 列（主表/单列价表），不属 L3/L4 范围。"
       % (len(rows), sum(r_.values()), sum(p_.values()), 622 - len(rows)), "",
       "## L3 县市表（县区列名已取到）", "",
       "| 期次 | 页 | 县区列名 | 列数 | 行数 |", "|---|---|---|---|---|"]
for r in l3:
    md.append("| %s | %s | %s | %s | %s |" % (r["期次"], r["页"], r["县区词"], r["县区列数"], r["行数"]))
md += ["", "**只有萍乡四县表被识别成 L3（逐期各 1 页，共 7 页）**；九江/上饶/吉安/抚州的多县表被判进 L4，"
       "原因是那些页表头带里同时有「备注」列、且县区名与价格数字在同一格（如 `德安县630`）——"
       "本版正则只抽 `XX县`、能取到的主体被判定逻辑的先后顺序挡在 L3 之外，属**判定顺序**问题，不是取不到字。", "",
       "## 取不到县区词的页", "",
       "- L4（451 页）：表头带含「备注」列、县区词 <2，未判 L3；其中一部分实际是多县表，需把「县区数 ≥2 优先于备注列」的判定顺序调过来再跑一次。",
       "- 全省表（13 页）：表头就一个价格列，返 `全省` 正确。",
       "- 无 UNKNOWN 页（表头带 OCR 均有输出）。", "",
       "## 用途", "",
       "p123 一页已证明「县区名就在表头格内」，20,818 行 `全省` 的城市归属因此**可复算**："
       "按列名 → 城市，逐列展开即可，不必再碰页眉 OCR。本轮只到「列名可得」这一步，不写库。"]
open(os.path.join(GATE, "L3L4_列名城市映射.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
print("-> md 重写：", dict(agg))
