# -*- coding: utf-8 -*-
"""只挑实质差异：基价/六项费用/单位系数，对照语料 CSV 与恒等式，判定谁是正确值。只读。"""
import csv, io, os, sqlite3, sys
from collections import Counter
sys.stdout.reconfigure(encoding="utf-8")
WS = r"D:\dsh\计价软件"
DB = os.path.join(WS, "out", "sjms_quota.sqlite")
SRC = r"C:\Users\admin\Documents\deepseek-harness\default-workspace\sjms-re\out"
FEE = ["基价", "人工费", "材料费", "机械费", "其他", "主材", "设备"]
COLS = ["库", "文件", "记录号"] + FEE + ["单位系数", "编号", "名称", "单位"]

c = sqlite3.connect("file:%s?mode=ro" % DB.replace("\\", "/"), uri=True)
c.row_factory = sqlite3.Row
sel = ",".join('"%s"' % x for x in COLS)
new = {(r["库"], r["文件"], r["记录号"]): dict(r) for r in c.execute("select %s from sjms_norm" % sel)}
old = {(r["库"], r["文件"], r["记录号"]): dict(r) for r in c.execute("select %s from quota" % sel)}
c.close()

def f(v):
    return None if v is None else float(v)

sub = []
for k in sorted(set(new) & set(old)):
    d = {}
    for col in FEE + ["单位系数"]:
        a, b = f(new[k][col]), f(old[k][col])
        if (a is None) != (b is None) or (a is not None and abs(a - b) > 1e-6):
            d[col] = (a, b)
    if d:
        sub.append((k, d, new[k], old[k]))
print("实质差异行 %d" % len(sub))
print("字段分布：", dict(Counter(f for _, d, _, _ in sub for f in d)))

# 语料原文
raw = {}
with io.open(os.path.join(SRC, "定额库.csv"), encoding="utf-8-sig", newline="") as fh:
    for r in csv.DictReader(fh):
        k = (r["库"], r["文件"], int(r["记录号"]) if r["记录号"].isdigit() else r["记录号"])
        raw[k] = r

print("\n%-22s %-8s %10s %10s %10s  %s" % ("键", "字段", "新表", "旧表", "语料CSV", "判定"))
judge = Counter()
rows_out = []
for k, d, n, o in sub:
    r = raw.get(k)
    for col, (a, b) in d.items():
        cv = r.get(col) if r else None
        cn = None if (cv or "").strip() == "" else float(cv)
        if cn is None:
            who = "语料空值"
        elif abs(cn - (a if a is not None else -9e9)) < 1e-6:
            who = "等于新表"
        elif abs(cn - (b if b is not None else -9e9)) < 1e-6:
            who = "等于旧表"
        else:
            who = "都不等"
        judge[who] += 1
        rows_out.append((k, col, a, b, cn, who))
print("\n".join("%-22s %-8s %10s %10s %10s  %s" % (str(x[0][2]) + " " + x[0][0], x[1], x[2], x[3], x[4], x[5])
                for x in rows_out[:40]))
print("\n判定分布：", dict(judge))

print("\n== 恒等式校验（各自满足 基价=六项 的行数）==")
def ok_identity(d):
    v = [d[x] for x in FEE]
    if any(u is None for u in v):
        return None
    return abs(v[0] - sum(v[1:])) <= 0.011
okn = oko = 0
bad = []
for k, d, n, o in sub:
    a, b = ok_identity(n), ok_identity(o)
    okn += 1 if a else 0
    oko += 1 if b else 0
    if a is not b:
        bad.append((k, "新满足" if a else "旧满足"))
print("  差异行中：新表满足恒等式 %d ｜ 旧表满足 %d ｜ 共 %d" % (okn, oko, len(sub)))
print("  仅一方满足：", bad[:10], "共", len(bad))
