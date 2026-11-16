# -*- coding: utf-8 -*-
"""把重复表改成视图（唯一事实源=quota/consumption），并落差异清单。

动作：
  1. 备份库；
  2. DROP TABLE sjms_norm / sjms_consumption；
  3. 建 v_sjms_norm / v_sjms_consumption（补 series / provenance 两列常量）；
  4. 落差异清单 CSV（36 行七项费用 + 5 行单位系数，均为「语料空值 vs 旧表补 0」）；
  5. 更新 quota_meta。
幂等：重复跑只会重建视图。
"""
import csv, io, os, shutil, sqlite3, sys, time
sys.stdout.reconfigure(encoding="utf-8")
WS = r"D:\dsh\计价软件"
DB = os.path.join(WS, "out", "sjms_quota.sqlite")
SRC = r"C:\Users\admin\Documents\deepseek-harness\default-workspace\sjms-re\out"
OUTCSV = os.path.join(WS, "out", "reports", "sjms_norm_vs_quota_差异_20261116.csv")
SERIES = "江西2004/2006·神机妙算序列"
PROV = r"corpus=sjms-re/out; assess=out\reports\sjms语料_可用性评估_20261116.md"
FEE = ["基价", "人工费", "材料费", "机械费", "其他", "主材", "设备"]

# 先取差异（在改之前，两表都在）
con = sqlite3.connect(DB)
con.row_factory = sqlite3.Row
cur = con.cursor()
cols = ["库", "文件", "记录号"] + FEE + ["单位系数", "编号", "名称", "单位"]
sel = ",".join('"%s"' % x for x in cols)
new = {(r["库"], r["文件"], r["记录号"]): dict(r) for r in cur.execute("select %s from sjms_norm" % sel)}
old = {(r["库"], r["文件"], r["记录号"]): dict(r) for r in cur.execute("select %s from quota" % sel)}
raw = {}
with io.open(os.path.join(SRC, "定额库.csv"), encoding="utf-8-sig", newline="") as fh:
    for r in csv.DictReader(fh):
        k = (r["库"], r["文件"], int(r["记录号"]) if r["记录号"].isdigit() else r["记录号"])
        raw[k] = r

rows = []
for k in sorted(set(new) & set(old)):
    n, o = new[k], old[k]
    for col in FEE + ["单位系数"]:
        a, b = n[col], o[col]
        if (a is None) != (b is None) or (a is not None and abs(float(a) - float(b)) > 1e-6):
            cv = (raw.get(k, {}).get(col) or "").strip()
            rows.append([k[0], k[1], k[2], o["编号"] or "", o["名称"] or "", col,
                         "" if a is None else a, b, cv or "(空)",
                         "旧表补0" if cv == "" else "需人工复核"])
print("差异格 %d 行（按格计）" % len(rows))
os.makedirs(os.path.dirname(OUTCSV), exist_ok=True)
with io.open(OUTCSV, "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["库", "文件", "记录号", "编号", "名称", "字段", "新表(语料原始)", "旧表(quota)", "语料CSV原文", "判定"])
    w.writerows(rows)
keys = sorted({(r[0], r[1], r[2]) for r in rows})
print("涉及 %d 行：%s" % (len(keys), dict(((b, f), sum(1 for r in rows if r[1] == f)) for _, b, f in keys[:0])))

# 备份
bak = DB + ".bak_views_" + time.strftime("%Y%m%d_%H%M%S")
shutil.copy2(DB, bak)
print("已备份 ->", os.path.basename(bak))

cur.execute("pragma foreign_keys=off")
cur.execute('drop table if exists sjms_norm')
cur.execute('drop table if exists sjms_consumption')
cur.execute('drop view if exists v_sjms_norm')
cur.execute('drop view if exists v_sjms_consumption')

cur.execute("""create view v_sjms_norm as
    select "库","文件","记录号","编号","编号2","名称","单位","单位系数","基价","人工费",
           "材料费","机械费","其他","主材","设备","工作内容","消耗量合计","与基价差额","消耗量校验",
           '%s' as series, '%s' as provenance
    from quota""" % (SERIES, PROV))
cur.execute("""create view v_sjms_consumption as
    select "库","文件","定额编号","材料编码","名称","单位","单价","数量","合价",
           '%s' as series, '%s' as provenance
    from consumption""" % (SERIES, PROV))

meta = {
    "source_of_truth": "quota / consumption（唯一事实源）；sjms_norm / sjms_consumption 已降为视图 v_sjms_norm / v_sjms_consumption",
    "already_ingested": ("本语料此前已入该库（quota 24,148 / consumption 324,243 / material_price 67,452 / "
                         "quota_notes 7,815 / std13_bill 2,408 等 14 表）；2026-11-16 建库前未核对，"
                         "曾误按「新建」再建一份同名数据，已改为视图，禁止再建物理表"),
    "diff_norm_vs_quota": ("36 行七项费用 + 5 行单位系数差异：全部为「语料 CSV 原文为空、quota 补 0.0」。"
                           "判定=旧表已被规范化（空值补 0），新表是语料原始空值 → 以 quota 为准；"
                           "这 41 个 0 不是价格/系数，下游不得据此判「基价为 0」。明细 "
                           "out\\reports\\sjms_norm_vs_quota_差异_20261116.csv"),
    "views": "v_sjms_norm / v_sjms_consumption（含 series、provenance 常量列）",
}
for k, v in meta.items():
    cur.execute("insert or replace into quota_meta(key,value) values(?,?)", (k, v))
# 刷新计数
cnt = {t: cur.execute("select count(*) from %s" % t).fetchone()[0]
       for t in ("quota", "consumption", "fee2017_tables", "sjms_fee_check")}
cnt["v_sjms_norm"] = cur.execute("select count(*) from v_sjms_norm").fetchone()[0]
cnt["v_sjms_consumption"] = cur.execute("select count(*) from v_sjms_consumption").fetchone()[0]
cur.execute("insert or replace into quota_meta(key,value) values(?,?)",
            ("tables", str(cnt).replace("'", '"')))
con.commit()
con.close()
print("表行数/视图行数：", cnt)
print("->", OUTCSV)
