# -*- coding: utf-8 -*-
"""写库级元数据（供引擎自动带出，不靠手写）：
  info_meta(key, value)：
    2021_intake            2021 年信息价入库 8/12 期（04/05/06/07/08/09/10/12）；01/02/03/11 因缺规格抽检未达标暂不入库
    intake_by_year         各年入库期数
    counting_rule          跨期比较用 rows_dedup；材料种数用 distinct_material
    vertical_layout        2023–2026 已含竖版单市表（补入 +87,713 行）
    layout_conflict        横竖版冲突 6 组，两条均 usable=0，待人工判
用法：python write_meta.py
"""
import os, sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
con = sqlite3.connect(DB)
cur = con.cursor()
cur.execute("create table if not exists info_meta(key text primary key, value text)")
yrs = cur.execute("""select substr(period,1,4) y, count(distinct period) from info_price
                     group by y order by y""").fetchall()
intake = "；".join("%s 年 %d 期" % (y, n) for y, n in yrs)
p2021 = ", ".join(r[0] for r in cur.execute(
    "select distinct period from info_price where period like '2021-%' order by 1"))
missing = [p for p in ("2021-01", "2021-02", "2021-03", "2021-11") if p not in p2021.split(", ")]
meta = {
    "2021_intake": "2021 年信息价入库 %d/12 期（%s）；%s 因缺规格抽检未达标暂不入库"
                   % (len(p2021.split(", ")), p2021.replace("2021-", ""), "、".join(x[-2:] for x in missing)),
    "intake_by_year": intake,
    "counting_rule": "跨期比较用 rows_dedup；材料种数用 distinct_material；rows 仅物理行数",
    "vertical_layout": "2023–2026 已含竖版单市表（补入 +87,713 行）；布局列 src_layout 可筛",
    "layout_conflict": "横竖版冲突 6 组：两条均保留、usable=0、conflict_flag=LAYOUT_V01..V06，待人工判",
    "unknown_rows": "price_scope='UNKNOWN' 的行 usable=0，不参与任何统计与取价",
    "layout_verify": ("2021-06 横版列位抽检 9/10（1 条 LOCATE_AMBIGUOUS，无串列）；"
                      "2023–26 横版抽检 34/40=85%，相邻列命中 0，无法解释 6（其中 4 条为校验器取格把单位/税率并词，2 条待人工）"
                      "→ 2023–26 城市列位校验=未完成，行数(213,238)与材料种数(99,012)仅为解析产物口径，不得对外引用"),
    "usable_gate": ("usable=0 分四档：UNKNOWN 110（真不可用）、REF_OTHER_TABLE 920（可追缺价，将来回填，不进覆盖率分母）、"
                    "解析剔除 2,722、PRICE_SUSPECT（MAD 离群，含 7,833 条 PENDING_50X 待判）；usable=1 数值待离群口径定后确认"),
}
for k, v in meta.items():
    cur.execute("insert or replace into info_meta(key,value) values(?,?)", (k, v))
con.commit()
print("== info_meta ==")
for k, v in cur.execute("select key, value from info_meta order by key"):
    print("  %-16s %s" % (k, v))
con.close()
