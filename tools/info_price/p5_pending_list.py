# -*- coding: utf-8 -*-
"""P5 待定位清单：2021-04 / 2021-06 的硬错误行按页聚集，标注该页是否已有 OCR blocks。"""
import csv, json, os, sys
from collections import defaultdict
sys.stdout.reconfigure(encoding="utf-8")
import sqlite3

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
BLK = r"D:\dsh\计价软件\out\信息价\ocr2021_blocks"
REPAIR = r"D:\dsh\计价软件\out\信息价\ocr2021_06_repair"


def pages_with_blocks(issue, src_name):
    """返回该期已 OCR 的页集合（两块来源合并）。"""
    pages = set()
    ym = issue.replace("-", "")[:6]
    p1 = os.path.join(BLK, "upright_%s.jsonl" % ym)
    if os.path.exists(p1):
        with open(p1, encoding="utf-8") as fh:
            for line in fh:
                pages.add(json.loads(line)["page"])
    if os.path.isdir(REPAIR):
        for f in os.listdir(REPAIR):
            if f.endswith(".ocr.jsonl") and src_name[:12] in f:
                with open(os.path.join(REPAIR, f), encoding="utf-8") as fh:
                    for line in fh:
                        pages.add(json.loads(line)["page"])
    return pages


con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
summary = []
for issue in ("2021-04", "2021-06"):
    src = con.execute("select distinct src_pdf from info_price where issue=?", (issue,)).fetchone()[0]
    have = pages_with_blocks(issue, src)
    rows = [dict(r) for r in con.execute("""select page,seq,name,ifnull(spec,'') spec,ifnull(city,'') city,
            ifnull(unit,'') unit,price,hard_error from info_price
            where issue=? and ifnull(hard_error,'')<>'' order by page, seq""", (issue,))]
    out = os.path.join(GATE, "P5_%s_待定位.csv" % issue)
    with open(out, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["页", "序号", "名称", "规格", "城市", "库内单位", "库内价格", "hard_error", "是否已有OCR blocks"])
        for r in rows:
            w.writerow([r["page"], r["seq"], r["name"], r["spec"], r["city"], r["unit"], r["price"],
                        r["hard_error"], "有" if r["page"] in have else "无"])
    byp = defaultdict(int)
    for r in rows:
        byp[r["page"]] += 1
    covered = sum(v for p, v in byp.items() if p in have)
    summary.append((issue, len(rows), len(byp), covered, len(rows) - covered, len(have), out))
    print("%s：行 %d｜涉及页 %d｜已有 blocks 的页覆盖 %d 行、缺 %d 行｜该期 OCR 页数 %d -> %s"
          % (issue, len(rows), len(byp), covered, len(rows) - covered, len(have), out))

lines = ["# P5 待定位清单说明（2021-04 / 2021-06）", "",
         "用途：P5 要按「价格串找框」，先要知道每页找哪些串、找几个，以及哪些页根本没进过 OCR。", "",
         "| 期次 | 硬错误行 | 涉及页数 | 已有 blocks 覆盖 | 无 blocks 待补 | 该期 OCR 页数 |",
         "|---|---|---|---|---|---|"]
for s in summary:
    lines.append("| %s | %d | %d | %d 行 | %d 行 | %d 页 |" % (s[0], s[1], s[2], s[3], s[4], s[5]))
lines += ["", "## 按页行数", ""]
for issue in ("2021-04", "2021-06"):
    rows = list(csv.DictReader(open(os.path.join(GATE, "P5_%s_待定位.csv" % issue), encoding="utf-8-sig")))
    byp = defaultdict(int); have = {}
    for r in rows:
        byp[int(r["页"])] += 1; have[int(r["页"])] = r["是否已有OCR blocks"]
    lines.append("### %s（%d 行 / %d 页）" % (issue, len(rows), len(byp)))
    lines.append("")
    lines.append("| 页 | 行数 | 有无 blocks |")
    lines.append("|---|---|---|")
    for p in sorted(byp):
        lines.append("| %d | %d | %s |" % (p, byp[p], have[p]))
    lines.append("")
lines += ["## 怎么用", "",
          "1. 对「无 blocks」的页先用 rapidocr 跑一遍（`D:\\dsh\\_py_ocr` 在 sys.path），得词框；",
          "2. P5 定位规则见 `_gate\\解析器结构修复清单.md` P5 / P5-a：价格串找框 → 取 y 带 → 带内取单位/规格词；",
          "3. 同一价格串命中多框且名称无法区分 → `LOCATE_AMBIGUOUS`，不自动回填。"]
open(os.path.join(GATE, "P5_待定位说明.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
print("->", os.path.join(GATE, "P5_待定位说明.md"))
con.close()
