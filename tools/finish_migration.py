# -*- coding: utf-8 -*-
"""迁库收尾：重建派生库 table_registry 为 12 行完整登记，写库布局日志，再导出 12 张 CSV 并验收。"""
import os, sqlite3, subprocess, sys, json

OD = r"D:\dsh\计价软件\out"
DDB = os.path.join(OD, "gld_derived.sqlite")

ROWS = [
    ("std_conv_struct", "部分有效", "规则内容(name/conv_name/coef/byte_off)有效；sid/rec_id 是换算记录自增序，不得当子目 ID", ""),
    ("conversion_rule", "留档", "539 条去重规则（由旧 std_conv 派生），原始行有滑窗重复；仅留档", ""),
    ("conversion_rule_fj2017", "留档", "566 条房建2017 分支留档", ""),
    ("conv_norm_link", "已作废", "sid 恒等抄入 norm_rec_id（identity 6283/6283），非语义匹配；整表无效，保留作证伪证据", ""),
    ("conv_coverage_invalid", "已作废", "原登记名 conv_coverage 的表在 gld.sqlite 内从未存在（sqlite_master 命中 0），该登记行已删除、说明并入本行；覆盖率由 sid↔rec_id 编号巧合算得，不得引用", ""),
    ("coverage_stat_deprecated", "已废弃", "with_conv 全 0，旧 std_conv 滑窗错解残留；无有效替代（replaced_by 已置空）", ""),
    ("material_swap_pool", "有效资产", "7,694 族 / 35,743 成员，同族材料替换池；563 族全缺价需询价", ""),
    ("material_alias", "有效资产", "7,694 组别名/同族映射", ""),
    ("mix_material", "部分有效", "6,261 行，配比组成用量不可得（加密层），仅记材料项", ""),
    ("boq_norm_map", "候选", "68 行清单↔定额候选映射，全部需人工确认", ""),
    ("bq_rule_ocr_candidate", "候选", "470 条 GB/T 50854-2024 OCR 候选，未晋级；单位仅 4/470", ""),
    ("table_registry", "元数据", "派生表登记簿（迁库后重建，死链已清）", ""),
]

c = sqlite3.connect(DDB)
cur = c.cursor()
cur.execute("DROP TABLE IF EXISTS table_registry")
cur.execute("""CREATE TABLE table_registry(
    name TEXT, status TEXT, note TEXT, replaced_by TEXT)""")
cur.executemany("INSERT INTO table_registry VALUES(?,?,?,?)", ROWS)
cur.execute("""CREATE TABLE IF NOT EXISTS db_layout(
    db TEXT, role TEXT, tables TEXT, note TEXT)""")
cur.execute("DELETE FROM db_layout")
cur.executemany("INSERT INTO db_layout VALUES(?,?,?,?)", [
    ("out\\gld.sqlite", "原料表唯一事实源（可重建）",
     "norm_item,material,clause,std_conv,text_table,bq_rule,standard_registry",
     "由 extract_gld.py(5) + multistandard_tables.py(2) 重建；凡不由这两个脚本生成的表一律不进"),
    ("out\\gld_derived.sqlite", "派生表库（本文件）", "12 张，见 table_registry",
     "不进 gld.sqlite；CSV 备份在 out\\gld_derived_export\\"),
])
c.commit()
print("== 派生库 table_registry: %d 行" % cur.execute("SELECT COUNT(*) FROM table_registry").fetchone()[0])
for r in cur.execute("SELECT name,status,replaced_by FROM table_registry ORDER BY name"):
    print("   ", r)
print("== db_layout: %d 行" % cur.execute("SELECT COUNT(*) FROM db_layout").fetchone()[0])
c.close()

print("")
print("== 导出 12 张 CSV")
r = subprocess.run([sys.executable, os.path.join(r"D:\dsh\计价软件\tools", "export_derived_tables.py")],
                   capture_output=True, text=True, encoding="utf-8", errors="replace")
print(r.stdout or "")
if r.returncode != 0:
    print("!! rc=", r.returncode, r.stderr[-2000:])
