# -*- coding: utf-8 -*-
"""对已转换的 55 个件做表-09 明细诊断：工作表名、变体、0 配对原因。只读。"""
import csv, os, sys, zipfile, re
from collections import Counter
sys.stdout.reconfigure(encoding="utf-8")
INV = r"D:\dsh\计价软件\out\nas_table09_gold_inventory.csv"
WORK = r"D:\dsh\计价软件\_tmp\lo_hits"
SHEET_RE = re.compile(rb'<sheet[^>]*name="([^"]*)"')

inv = list(csv.DictReader(open(INV, encoding="utf-8-sig")))
print("清单 %d 行" % len(inv))
zero, ok, fail = [], [], []
for r in inv:
    n = int(r["配对条数"])
    (ok if n else (fail if r["备注"] else zero)).append(r)
print("有配对 %d ｜ 0 配对 %d ｜ 转换失败 %d" % (len(ok), len(zero), len(fail)))

def sheets_of(path):
    if not path.lower().endswith((".xlsx", ".xlsm")):
        return []
    try:
        with zipfile.ZipFile(path) as z:
            xml = z.read("xl/workbook.xml")
        return [m.decode("utf-8", "replace") for m in SHEET_RE.findall(xml)]
    except Exception:  # noqa: BLE001
        return []

print("\n== 0 配对的件：表-09 工作表情况 ==")
for r in zero:
    # 找转换后的 xlsx（hash 命名）
    cands = [f for f in os.listdir(WORK) if f.endswith(".xlsx") and os.path.splitext(os.path.basename(r["绝对路径"]))[0] in f]
    sh = sheets_of(os.path.join(WORK, cands[0])) if cands else []
    t09 = [s for s in sh if "表-09" in s or "综合单价分析" in s]
    print("  %-30s sheets=%2d 表09=%s" % (os.path.basename(r["绝对路径"])[:30], len(sh), t09[:3] or "无"))

print("\n== 全体表-09 变体统计 ==")
kinds = Counter()
for r in inv:
    cands = [f for f in os.listdir(WORK) if f.endswith(".xlsx") and os.path.splitext(os.path.basename(r["绝对路径"]))[0] in f]
    if not cands:
        kinds["转换失败"] += 1
        continue
    sh = sheets_of(os.path.join(WORK, cands[0]))
    t09 = [s for s in sh if "表-09" in s or "综合单价分析" in s]
    if not t09:
        kinds["无表09(字节误命中)"] += 1
    else:
        for s in t09:
            k = ("招投标专用" if "招投标专用" in s else "不含风险" if "不含风险" in s
                 else "表-09-1" if "表-09-1" in s else "主表")
            kinds[k] += 1
for k, v in kinds.most_common():
    print("  %-18s %d" % (k, v))
