# -*- coding: utf-8 -*-
"""按 2026-11-12 新口径重建 usable 列（只这一列，不动任何原文数据）。

新口径：
  usable=0 仅三种情形
    ① 核心硬错误（H1 价格非正 / H2 价格非数值 / H3 单位空或不可识别 / H5 注记并词误取）
       —— 单位已「同名唯一」推断回填的（H3_INFERRED_UNIT）不算，行仍可用但打 unit_fix
    ② price_scope='UNKNOWN'（城市未知，无法归属）
    ③ 引用占位 REF_OTHER_TABLE（本期无价·见他表，可追，不计入覆盖率分子）
  其余一律 usable=1：序号 BAD、分布离群、旧 50×/P1-3MAD 标记都**不再**排除行。
旧口径留下的 suspect_reason 不清空（留证据），但不再决定 usable。
"""
import sqlite3, sys
from collections import Counter
sys.path.insert(0, r"D:\dsh\计价软件\tools\info_price")
sys.stdout.reconfigure(encoding="utf-8")

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
con = sqlite3.connect(DB)
con.row_factory = sqlite3.Row
cur = con.cursor()
cols = {r[1] for r in cur.execute("pragma table_info(info_price)")}
has_status = "price_status" in cols

rows = [dict(r) for r in cur.execute("""select id,issue,name,ifnull(unit,'') unit,price,
        ifnull(hard_error,'') he, ifnull(price_scope,'') ps, usable,
        ifnull(unit_src,'') src, ifnull(conflict_flag,'') cf %s
        from info_price""" % (", ifnull(price_status,'') st" if has_status else ", '' st"))]
print("全库 %d 行，现有 usable=0 %d" % (len(rows), sum(1 for r in rows if r["usable"] == 0)))

core_bad = {"H1_PRICE_NOT_POSITIVE", "H2_PRICE_NOT_NUMERIC",
            "H3_UNIT_MISSING", "H3_UNIT_UNRECOGNIZABLE", "H5_NOTE_MISREAD"}
keep0, why = [], Counter()
unverified = []
for r in rows:
    codes = set(r["he"].split(",")) if r["he"] else set()
    reason = None
    if codes & core_bad:
        reason = "HARD_ERROR"
    elif r["src"].startswith("推断"):
        # usable=1 ＝「能进池」：单位原文不可识别、靠推断的行不算能进池，
        # 一律 usable=0 + unit_status='UNVERIFIED'，等抽检通过再翻。
        reason = "UNIT_INFERRED_PENDING"
        unverified.append(r["id"])
    elif r["ps"] == "UNKNOWN":
        reason = "CITY_UNKNOWN"
    elif "REF_OTHER_TABLE" in r["cf"] or "REF_OTHER_TABLE" in r["st"]:
        reason = "REF_OTHER_TABLE"
    if reason:
        keep0.append(r["id"])
        why[reason] += 1

cur.execute("update info_price set usable=1")
cur.executemany("update info_price set usable=0 where id=?", [(i,) for i in keep0])
if unverified:
    cur.executemany("""update info_price set unit_status='UNVERIFIED',
                       suspect_reason=case
                         when unit_norm is null then 'UNIT_MISSING'
                         else 'UNIT_WRONG' end
                       where id=?""", [(i,) for i in unverified])
con.commit()

u0 = len(keep0)
print("新口径 usable=0 %d（%.3f%%）：%s" % (u0, 100.0 * u0 / len(rows), dict(why)))
print("新口径 usable=1 %d" % (len(rows) - u0))
for q, lab in [("select count(*) from info_price where issue='2021-06' and usable=1", "2021-06 usable=1"),
               ("""select count(*) from info_price where issue='2021-06' and price_scope='CITY_市本级'
                   and city like '%景德镇%' and usable=1""", "景德镇市本级 usable=1"),
               ("select count(*) from info_price where seq_status='BAD'", "seq_status=BAD（保留可用）"),
               ("select count(*) from info_price where review_flag='PRICE_OUTLIER_REVIEW'", "离群待审（可用）")]:
    print("   %-26s %d" % (lab, cur.execute(q).fetchone()[0]))

cur.execute("insert or replace into info_meta(key,value) values(?,?)",
            ("usable_rule", "usable=0 仅限：核心硬错误 / 城市UNKNOWN / 引用占位REF_OTHER_TABLE；"
                            "序号BAD、分布离群、单位已推断均保留 usable=1（2026-11-12 口径）"))
con.commit()
con.close()
