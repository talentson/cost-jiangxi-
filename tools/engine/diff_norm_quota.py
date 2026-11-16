# -*- coding: utf-8 -*-
"""查清 sjms_norm 与 quota 的 36 行差异，并以语料 CSV 原文作第三方裁决。只读。"""
import csv, io, os, sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
WS = r"D:\dsh\计价软件"
DB = os.path.join(WS, "out", "sjms_quota.sqlite")
SRC = r"C:\Users\admin\Documents\deepseek-harness\default-workspace\sjms-re\out"

c = sqlite3.connect("file:%s?mode=ro" % DB.replace("\\", "/"), uri=True)
c.row_factory = sqlite3.Row
for t in ("quota", "consumption"):
    print("== %s 列 ==" % t)
    cols = [r[1] for r in c.execute("pragma table_info(%s)" % t)]
    print("  ", cols)
    print("   样例:", dict(c.execute("select * from %s limit 1" % t).fetchone()))

print("\n== 键集差异 ==")
k1 = {(r[0], r[1], r[2]) for r in c.execute('select "库","文件","记录号" from sjms_norm')}
k2 = {(r[0], r[1], r[2]) for r in c.execute("select 库,文件,记录号 from quota")} if True else set()
print("  sjms_norm %d ｜ quota %d ｜ 仅新 %d ｜ 仅旧 %d" % (len(k1), len(k2), len(k1 - k2), len(k2 - k1)))

# 逐行比 19 列
cols19 = ["库", "文件", "记录号", "编号", "编号2", "名称", "单位", "单位系数", "基价", "人工费",
          "材料费", "机械费", "其他", "主材", "设备", "工作内容", "消耗量合计", "与基价差额", "消耗量校验"]
qcols = [r[1] for r in c.execute("pragma table_info(quota)")]
shared = [x for x in cols19 if x in qcols]
print("  两表共有列 %d：%s" % (len(shared), shared))
print("  quota 独有：", [x for x in qcols if x not in cols19])
print("  sjms_norm 独有：", [x for x in cols19 if x not in qcols])

sel_new = ",".join('"%s"' % x for x in shared)
sel_old = ",".join('"%s"' % x for x in shared)
new = {(r["库"], r["文件"], r["记录号"]): dict(r) for r in c.execute("select %s from sjms_norm" % sel_new)}
old = {(r["库"], r["文件"], r["记录号"]): dict(r) for r in c.execute("select %s from quota" % sel_old)}

diffs = []
for k in sorted(set(new) & set(old)):
    d = {}
    for f in shared:
        a, b = new[k][f], old[k][f]
        if isinstance(a, float) or isinstance(b, float):
            if (a is None) != (b is None) or (a is not None and abs(float(a) - float(b)) > 1e-9):
                d[f] = (a, b)
        elif (a or "") != (b or ""):
            d[f] = (a, b)
    if d:
        diffs.append((k, d))
print("\n== 字段级差异行 %d 条 ==" % len(diffs))
from collections import Counter
fc = Counter()
for k, d in diffs:
    for f in d:
        fc[f] += 1
print("  差异字段分布：", dict(fc))
for k, d in diffs[:40]:
    print("  %s p%s rec%s" % k)
    for f, (a, b) in d.items():
        print("     %-10s 新=%r  旧=%r" % (f, a, b))
c.close()

# 语料 CSV 原文对照
print("\n== 语料 CSV 原文对照（仅差异行）==")
want = {k for k, _ in diffs}
with io.open(os.path.join(SRC, "定额库.csv"), encoding="utf-8-sig", newline="") as f:
    for r in csv.DictReader(f):
        k = (r["库"], r["文件"], int(r["记录号"]) if r["记录号"].isdigit() else r["记录号"])
        if k in want:
            print("  %s p%s rec%s | 编号=%r 名称=%r 单位=%r 基价=%r 消耗量合计=%r 差额=%r 校验=%r"
                  % (k[0], "", k[2], r["编号"], r["名称"], r["单位"], r["基价"],
                     r["消耗量合计"], r["与基价差额"], r["消耗量校验"]))
