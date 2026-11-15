# -*- coding: utf-8 -*-
"""收尾计价引擎点名的三处冲突：①报告_接口.md 85.30% 撤回；②conv_norm_link.csv 标 invalid；
   ③gld.sqlite.table_registry 自相矛盾 + coverage_stat_deprecated.replaced_by 方向。"""
import os, csv, sqlite3, shutil

OD = r"D:\dsh\计价软件\out"
D = os.path.join(OD, "换算与组价")
DB = os.path.join(OD, "gld.sqlite")

print("== 1) table_registry 现状")
c = sqlite3.connect(DB)
cur = c.cursor()
tabs = [r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
print("   表数 =", len(tabs))
if "table_registry" in tabs:
    cols = [r[1] for r in cur.execute("PRAGMA table_info(table_registry)")]
    print("   table_registry 列 =", cols)
    for r in cur.execute("SELECT * FROM table_registry"):
        print("    ", r)
else:
    print("   table_registry 不存在")

print("")
print("== 2) 标记 conv_norm_link.csv invalid")
p = os.path.join(D, "conv_norm_link.csv")
if os.path.exists(p):
    rows = list(csv.DictReader(open(p, encoding="utf-8-sig", newline="")))
    cols = list(rows[0].keys())
    for r in rows:
        r["valid"] = "0"
        r["invalid_reason"] = "sid 恒等抄入 norm_rec_id（identity 6283/6283），非语义匹配，禁止 join norm_item"
    shutil.copy2(p, p + ".bak")
    with open(p, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols + ["valid", "invalid_reason"])
        w.writeheader()
        for r in rows:
            w.writerow(r)
    print("   %s：%d 行，已加 valid=0 / invalid_reason（原文件备份 .bak）" % (os.path.basename(p), len(rows)))

print("")
print("== 3) conv_coverage.csv → 加 INVALID 标记并改名")
p2 = os.path.join(D, "conv_coverage.csv")
if os.path.exists(p2):
    rows = list(csv.DictReader(open(p2, encoding="utf-8-sig", newline="")))
    cols = list(rows[0].keys())
    for r in rows:
        r["valid"] = "0"
        r["invalid_reason"] = "with_conv 由 sid↔rec_id 巧合派生，实锤 454/625；整表作废"
    out = os.path.join(D, "conv_coverage_INVALID.csv")
    with open(out, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols + ["valid", "invalid_reason"])
        w.writeheader()
        for r in rows:
            w.writerow(r)
    os.remove(p2)
    print("   conv_coverage.csv → conv_coverage_INVALID.csv（%d 行，valid=0）" % len(rows))

print("")
print("== 4) 修 table_registry 矛盾行")
if "table_registry" in tabs:
    cols = [r[1] for r in cur.execute("PRAGMA table_info(table_registry)")]
    print("   可用列:", cols)
    # 打印所有含 conv 的行，供人工确认后再改
    for r in cur.execute("SELECT * FROM table_registry"):
        if any(isinstance(x, str) and "conv" in x for x in r):
            print("   含conv行:", r)
c.close()
