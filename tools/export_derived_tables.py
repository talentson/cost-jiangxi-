# -*- coding: utf-8 -*-
"""派生表导出：从 out\\gld_derived.sqlite 导出全部业务表到 out\\gld_derived_export\\<表名>.csv，
附 _manifest.json（行数/列/sha256/有效性/再生方式）。
同时校验 gld.sqlite 只含 7 张原料表——多了就报警（Chief 2026-11-08 定规）。"""
import os, csv, json, hashlib, sqlite3, datetime

OD = r"D:\dsh\计价软件\out"
SRC = os.path.join(OD, "gld_derived.sqlite")
RAWDB = os.path.join(OD, "gld.sqlite")
OUT = os.path.join(OD, "gld_derived_export")
os.makedirs(OUT, exist_ok=True)

RAW = {"norm_item", "material", "clause", "std_conv", "text_table", "bq_rule", "standard_registry"}
SKIP = {"sqlite_sequence", "migration_log"}

META = {
    "std_conv_struct":     ("有效资产", "tools\\parse_std_conv_struct.py(数据侧)", "7,366 条规则内容(name/conv_name/coef/byte_off)有效；sid/rec_id 不得当子目 ID"),
    "conversion_rule":     ("留档", "计价引擎 tools\\engine\\parse_std_conv.py", "539 条去重规则（由旧 std_conv 派生，仅留档）"),
    "conversion_rule_fj2017": ("留档", "数据侧/引擎", "566 条，房建2017 分支留档"),
    "conv_norm_link":      ("已作废", "数据侧", "sid 恒等抄入 norm_rec_id（identity 6283/6283），全表无效；保留作证伪证据"),
    "conv_coverage_invalid":("已作废", "数据侧", "覆盖率 20 行，按编号巧合算得，不得引用"),
    "coverage_stat_deprecated":("已废弃", "数据侧", "with_conv 全 0，旧 std_conv 滑窗错解残留"),
    "material_swap_pool":  ("有效资产", "数据侧 tools\\export_mix_materials.py", "7,694 族 / 35,743 成员，同族材料替换池；563 族全缺价需询价"),
    "material_alias":      ("有效资产", "数据侧", "7,694 组别名/同族映射"),
    "mix_material":        ("部分有效", "数据侧", "6,261 行，组成用量不可得（加密层），仅记材料项"),
    "boq_norm_map":        ("候选", "数据侧", "68 行清单↔定额候选映射，全部需人工确认"),
    "bq_rule_ocr_candidate":("候选", "multistandard_tables.py", "470 条 OCR 候选，未晋级；单位仅 4/470"),
    "table_registry":      ("元数据", "多源", "派生表登记簿（迁移后重建，死链已清）"),
}

c = sqlite3.connect(SRC)
cur = c.cursor()
tabs = [r[0] for r in cur.execute(
    "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
biz = [t for t in tabs if t not in SKIP]
print("== 派生库 %s: %d 张（业务表 %d）" % (os.path.basename(SRC), len(tabs), len(biz)))

manifest = {
    "generated_at": datetime.datetime.now().isoformat(timespec="seconds"),
    "source_db": SRC,
    "rule": "gld.sqlite 只放 7 张原料表；派生表一律在 gld_derived.sqlite，并在此导出 CSV 兜底",
    "raw_tables_in_gld": sorted(RAW),
    "tables": {},
}
for t in biz:
    cols = [d[1] for d in cur.execute('PRAGMA table_info("%s")' % t)]
    rows = list(cur.execute('SELECT * FROM "%s"' % t))
    path = os.path.join(OUT, t + ".csv")
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for r in rows:
            w.writerow(["" if v is None else v for v in r])
    h = hashlib.sha256(open(path, "rb").read()).hexdigest()
    valid, owner, note = META.get(t, ("待定", "待核实", ""))
    manifest["tables"][t] = {"rows": len(rows), "cols": cols, "csv": path,
                             "bytes": os.path.getsize(path), "sha256": h,
                             "valid": valid, "owner": owner, "note": note}
    print("   %-28s %7d 行  %9d B  sha %s…" % (t, len(rows), os.path.getsize(path), h[:12]))

mp = os.path.join(OUT, "_manifest.json")
with open(mp, "w", encoding="utf-8") as f:
    json.dump(manifest, f, ensure_ascii=False, indent=2)
print("")
print("== manifest -> %s" % mp)
print("== 合计 %d 张 / %d 行 / %.1f MB" % (
    len(manifest["tables"]), sum(v["rows"] for v in manifest["tables"].values()),
    sum(v["bytes"] for v in manifest["tables"].values()) / 1048576))
c.close()

# ---------- 校验 gld.sqlite 只剩原料表 ----------
if os.path.exists(RAWDB):
    r = sqlite3.connect(RAWDB)
    rt = [x[0] for x in r.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
    extra = [x for x in rt if x not in RAW and x != "sqlite_sequence"]
    print("")
    print("== gld.sqlite: %d 张 %s" % (len(rt), rt))
    print("   非原料表:", extra if extra else "无（合规）")
    r.close()
