# -*- coding: utf-8 -*-
"""迁库最终验收（Chief 四指标）：导出表数 / 迁走表数 / 重建后表数 / 死链是否清零。
含与迁库前备份的行数逐表比对，确保 0 丢行。"""
import os, re, json, sqlite3, glob, py_compile

ROOT = r"D:\dsh\计价软件"
OD = os.path.join(ROOT, "out")
G = os.path.join(OD, "gld.sqlite")
D = os.path.join(OD, "gld_derived.sqlite")
BAK = sorted(glob.glob(os.path.join(OD, "_bak", "gld.sqlite.bak_*")))[-1]
EXP = os.path.join(OD, "gld_derived_export")

RAW = ["bq_rule", "clause", "material", "norm_item", "standard_registry", "std_conv", "text_table"]
DERIVED = ["boq_norm_map", "bq_rule_ocr_candidate", "conv_coverage_invalid", "conv_norm_link",
           "conversion_rule", "conversion_rule_fj2017", "coverage_stat_deprecated",
           "material_alias", "material_swap_pool", "mix_material", "std_conv_struct", "table_registry"]

print("====== 指标 1：导出表数 ======")
fs = [f for f in sorted(glob.glob(os.path.join(EXP, "*.csv")))]
mf = json.load(open(os.path.join(EXP, "_manifest.json"), encoding="utf-8"))
print("  CSV 文件:", len(fs), "份（含 db_layout）；manifest 表数:", len(mf["tables"]))
print("  行数合计:", sum(v["rows"] for v in mf["tables"].values()),
      " 字节合计: %.1f MB" % (sum(v["bytes"] for v in mf["tables"].values()) / 1048576))
miss = [t for t in DERIVED if t not in mf["tables"]]
print("  12 张派生表是否都导出:", "是" if not miss else "缺 %s" % miss)

print("")
print("====== 指标 2：迁走表数 ======")
dc = sqlite3.connect(D)
dt = [r[0] for r in dc.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
biz = [t for t in dt if t not in ("sqlite_sequence", "migration_log", "db_layout")]
print("  派生库业务表:", len(biz), biz)
print("  12 张是否全在:", all(t in dt for t in DERIVED))

print("")
print("====== 指标 3：重建后表数（gld.sqlite）======")
gc = sqlite3.connect(G)
gt = [r[0] for r in gc.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
print("  当前:", len(gt), gt)
print("  是否恰为 7 张原料表:", "是" if gt == RAW else "否")
print("  大小: %d B / %.2f MB（迁库前 %.2f MB）" % (
    os.path.getsize(G), os.path.getsize(G) / 1048576, os.path.getsize(BAK) / 1048576))

# 静态验证：重建脚本只建 7 张
src = open(os.path.join(ROOT, "tools", "extract_gld.py"), encoding="utf-8").read()
ms = open(os.path.join(ROOT, "tools", "multistandard_tables.py"), encoding="utf-8").read()
e_tabs = sorted(set(re.findall(r"CREATE TABLE (?:IF NOT EXISTS )?(\w+)", src)))
print("  extract_gld.py 建表:", e_tabs, "(%d)" % len(e_tabs))
print("  multistandard_tables.py 建表:", sorted(set(re.findall(
    r"CREATE TABLE (?:IF NOT EXISTS )?(\w+)", ms))))
print("  bq_rule_ocr_candidate 是否已改派生库连接:", "dc.execute" in ms and "sqlite3.connect(DERIVED)" in ms)
for f in ("extract_gld.py", "multistandard_tables.py", "export_derived_tables.py"):
    py_compile.compile(os.path.join(ROOT, "tools", f), doraise=True)
print("  三脚本语法: OK")

print("")
print("====== 指标 4：死链是否清零 ======")
tr = list(dc.execute("SELECT name,status,replaced_by FROM table_registry"))
alltabs = set(dt)
bad = [r for r in tr if r[2] and r[2] not in alltabs]
print("  table_registry 行数:", len(tr), "（应为 12）")
print("  replaced_by 非空且指向不存在表:", bad if bad else "无 → 死链清零")
print("  conv_coverage 是否仍在登记簿:", any(r[0] == "conv_coverage" for r in tr))
print("  conv_coverage 表是否存在($G):", gc.execute(
    "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='conv_coverage'").fetchone()[0])

print("")
print("====== 附加：行数 0 丢失校验（与迁库前备份逐表比）======")
bc = sqlite3.connect(BAK)
ok = True
for t in RAW:
    a = bc.execute('SELECT COUNT(*) FROM "%s"' % t).fetchone()[0]
    b = gc.execute('SELECT COUNT(*) FROM "%s"' % t).fetchone()[0]
    flag = "OK" if a == b else "DIFF"
    if a != b:
        ok = False
    print("  [原料] %-20s 备份=%-7d 现=%-7d %s" % (t, a, b, flag))
for t in DERIVED:
    if t not in alltabs:
        continue
    a = bc.execute('SELECT COUNT(*) FROM "%s"' % t).fetchone()[0]
    b = dc.execute('SELECT COUNT(*) FROM "%s"' % t).fetchone()[0]
    if t == "table_registry":
        print("  [派生] %-20s 备份=%-7d 现=%-7d （重建登记簿，行数变化属预期）" % (t, a, b))
        continue
    flag = "OK" if a == b else "DIFF"
    if a != b:
        ok = False
    print("  [派生] %-20s 备份=%-7d 现=%-7d %s" % (t, a, b, flag))
print("  结论:", "0 丢行" if ok else "有差异，需人工核对")
bc.close(); dc.close(); gc.close()
