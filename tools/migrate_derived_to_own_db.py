# -*- coding: utf-8 -*-
"""把 gld.sqlite 的 12 张派生表迁到独立库 out\\gld_derived.sqlite，再从 gld.sqlite 删除，
使 gld.sqlite 只剩 7 张原料表（extract_gld.py 5 + multistandard_tables.py 2）。
顺序：备份 → 建派生库 → 逐表校验行数 → DROP → VACUUM → 验收。全程可重放（幂等）。
"""
import os, sqlite3, datetime, shutil

ROOT = r"D:\dsh\计价软件"
OD = os.path.join(ROOT, "out")
SRC = os.path.join(OD, "gld.sqlite")
DST = os.path.join(OD, "gld_derived.sqlite")
BAK = os.path.join(OD, "_bak")
os.makedirs(BAK, exist_ok=True)

RAW = ["norm_item", "material", "clause", "std_conv", "text_table", "bq_rule", "standard_registry"]
DERIVED = ["boq_norm_map", "bq_rule_ocr_candidate", "conv_coverage_invalid", "conv_norm_link",
           "conversion_rule", "conversion_rule_fj2017", "coverage_stat_deprecated",
           "material_alias", "material_swap_pool", "mix_material", "std_conv_struct", "table_registry"]

# ---------- 0. 备份 ----------
ts = datetime.datetime.now().strftime("%m%d_%H%M%S")
bakp = os.path.join(BAK, "gld.sqlite.bak_%s" % ts)
shutil.copy2(SRC, bakp)
print("== 0) 备份 -> %s (%.2f MB)" % (bakp, os.path.getsize(bakp) / 1048576))

s = sqlite3.connect(SRC)
s.execute("ATTACH DATABASE ? AS d", (DST,))
sc = s.cursor()

# ---------- 1. 派生库建表 ----------
print("== 1) 建派生库表")
for t in DERIVED:
    sql = sc.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (t,)).fetchone()
    if not sql or not sql[0]:
        print("   !! 源库无表", t); continue
    sc.execute("DROP TABLE IF EXISTS d.\"%s\"" % t)
    # 把 CREATE TABLE xxx 改成 CREATE TABLE d.xxx
    create = sql[0]
    for pre in ("CREATE TABLE ", "CREATE TABLE IF NOT EXISTS "):
        if create.startswith(pre):
            rest = create[len(pre):]
            create = "CREATE TABLE IF NOT EXISTS d." + rest
            break
    sc.execute(create)
print("   完成")

# ---------- 2. 拷数据 ----------
print("== 2) 拷数据并校验行数")
ok = True
for t in DERIVED:
    try:
        n_src = sc.execute('SELECT COUNT(*) FROM "%s"' % t).fetchone()[0]
        n_dst = sc.execute('SELECT COUNT(*) FROM d."%s"' % t).fetchone()[0]
        if n_dst == 0 and n_src > 0:
            sc.execute('INSERT INTO d."%s" SELECT * FROM main."%s"' % (t, t))
            n_dst = sc.execute('SELECT COUNT(*) FROM d."%s"' % t).fetchone()[0]
        mark = "OK" if n_dst == n_src else "MISMATCH"
        if n_dst != n_src:
            ok = False
        print("   %-28s src=%-6d dst=%-6d %s" % (t, n_src, n_dst, mark))
    except Exception as e:
        ok = False
        print("   %-28s ERR %r" % (t, e))

# 索引也迁（若有）
idx = sc.execute("SELECT name, tbl_name, sql FROM main.sqlite_master WHERE type='index' AND sql IS NOT NULL").fetchall()
moved = 0
for nm, tb, sq in idx:
    if tb in DERIVED:
        try:
            sc.execute(sq.replace("CREATE INDEX ", "CREATE INDEX IF NOT EXISTS d.", 1)
                          .replace("CREATE UNIQUE INDEX ", "CREATE UNIQUE INDEX IF NOT EXISTS d.", 1))
            moved += 1
        except Exception as e:
            print("   索引迁移失败", nm, e)
print("   迁移索引:", moved)
s.commit()

if not ok:
    print("!! 行数不一致，停止 DROP，请人工核对")
    raise SystemExit(2)

# ---------- 3. 修派生库里的 table_registry（死链） ----------
print("== 3) 派生库 table_registry 死链修正")
try:
    rows = list(sc.execute("SELECT name,status,replaced_by FROM d.table_registry"))
    print("   修正前:", rows)
    sc.execute("DELETE FROM d.table_registry WHERE name='conv_coverage'")
    sc.execute("UPDATE d.table_registry SET replaced_by='', note=? WHERE name=?",
               ("原表 conv_coverage 在 gld.sqlite 内从未存在（sqlite_master 命中 0），本条已删除；"
                "本表是唯一实际覆盖率表，覆盖率由 sid↔rec_id 编号巧合算得，不得引用", "conv_coverage_invalid"))
    # 补登迁移后的 12 张表清单
    sc.execute("""CREATE TABLE IF NOT EXISTS d.migration_log(
        ts TEXT, action TEXT, detail TEXT)""")
    sc.execute("INSERT INTO d.migration_log VALUES(?,?,?)",
               (ts, "moved_from_gld",
                "12 张派生表自 gld.sqlite 迁入；gld.sqlite 只保留 7 张原料表：" + ",".join(RAW)))
    s.commit()
    print("   修正后:", list(sc.execute("SELECT name,status,replaced_by FROM d.table_registry")))
except Exception as e:
    print("   !! 失败:", e)

# ---------- 4. DROP + VACUUM ----------
print("== 4) 从 gld.sqlite 删除 12 张派生表")
before = os.path.getsize(SRC)
for t in DERIVED:
    sc.execute('DROP TABLE IF EXISTS main."%s"' % t)
s.commit()
sc.execute("VACUUM")
s.commit()
after = os.path.getsize(SRC)
print("   gld.sqlite %.2f MB -> %.2f MB" % (before / 1048576, after / 1048576))

# ---------- 5. 验收 ----------
print("")
print("== 5) 验收")
left = [r[0] for r in sc.execute("SELECT name FROM main.sqlite_master WHERE type='table' ORDER BY name")]
print("   gld.sqlite 表数:", len(left), left)
print("   原料表齐全:", all(t in left for t in RAW))
print("   派生表已清零:", all(t not in left for t in DERIVED))
for t in RAW:
    print("      %-20s %d" % (t, sc.execute('SELECT COUNT(*) FROM "%s"' % t).fetchone()[0]))
sc.execute("DETACH DATABASE d")
s.close()

d = sqlite3.connect(DST)
dc = d.cursor()
dt = [r[0] for r in dc.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
print("")
print("   派生库 %s: %.2f MB / %d 表" % (os.path.basename(DST), os.path.getsize(DST) / 1048576, len(dt)))
for t in dt:
    print("      %-28s %d" % (t, dc.execute('SELECT COUNT(*) FROM "%s"' % t).fetchone()[0]))
d.close()
