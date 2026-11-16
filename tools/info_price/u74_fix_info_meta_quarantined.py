# -*- coding: utf-8 -*-
"""重算并改写 `info_meta.quarantined_rows`：该说明是**对外披露**（`gen_material_diff` 表头②直接从
info_meta 读数），但它写的是 p24 非材料落地之前的全库数：unusable 10909、八项 8605。
现库实测 unusable 10933、八项 8607——差的 24 行正是 p24 标非材料的 24 行（其中 2 行同时带
序号连带，故八项只增 2）。说明文字复述数字，就会和字段各走各的；本脚本每次从库里现算再写。

分桶口径不另写：HAS_HARD / CAT 从 `gen_period_csv_20col.py` 静态取出（唯一来源）。
改前备份、改前后各打一次分布、幂等可重跑。
"""
import ast
import json
import os
import shutil
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DB = os.path.join(WS, "out", "信息价", "info_price.sqlite")
GATE = os.path.join(WS, "out", "信息价", "_gate", "表05_合盛路_五个数.json")
GEN = os.path.join(WS, "tools", "info_price", "gen_period_csv_20col.py")
SAFE = ("HAS_HARD", "CAT")


def load_sql_fragments():
    src = open(GEN, encoding="utf-8").read()
    ns = {}
    for node in ast.parse(src).body:
        if not isinstance(node, ast.Assign):
            continue
        names = [t.id for t in node.targets if isinstance(t, ast.Name)]
        if not names or any(n not in SAFE for n in names):
            continue
        seg = ast.get_source_segment(src, node)
        exec(compile(seg, GEN, "exec"), {"__builtins__": {}}, ns)
    miss = [k for k in SAFE if k not in ns]
    if miss:
        raise SystemExit("SQL 片段缺失 %s（%s）" % (miss, GEN))
    return ns


frag = load_sql_fragments()
HAS, CAT = frag["HAS_HARD"], frag["CAT"]

con = sqlite3.connect(DB)
q = lambda s: con.execute(s).fetchone()
tot = q("select count(*) from info_price")[0]
unu = q("select count(*) from info_price where usable=0")[0]
b = q("""select
 sum(case when usable=0 and (%s)='HARD' then 1 else 0 end),
 sum(case when usable=0 and (%s)='UNIT_MISSING' then 1 else 0 end),
 sum(case when usable=0 and (%s)='UNIT_WRONG' then 1 else 0 end),
 sum(case when usable=0 and (%s)='SEQ_SHIFT' then 1 else 0 end),
 sum(case when usable=0 and (%s)='CITY_UNKNOWN' then 1 else 0 end),
 sum(case when usable=0 and (%s)='NO_REASON' then 1 else 0 end),
 sum(case when usable=0 and (%s)='PRICE_PARSE_ERR' then 1 else 0 end),
 sum(case when usable=0 and (%s)='SOURCE_PRINT_ERR' then 1 else 0 end),
 sum(case when usable=0 and (%s)='NON_MATERIAL' then 1 else 0 end),
 sum(case when usable=0 and (%s)='NOTE_MISREAD' then 1 else 0 end)
 from info_price""" % ((CAT,) * 10))
(hard, um, uw, sq, cu, nr, pp, sp, nmat, nm) = b
eight = hard + um + uw + sq + cu + nr + pp + sp
h5 = q("select count(*) from info_price where hard_error like '%H5_%'")[0]
hardfield = q("select count(*) from info_price where length(coalesce(hard_error,''))>0")[0]

print("实测：rows %d｜unusable %d｜八项 %d｜非材料 %d｜注记互斥 %d｜H5 标注 %d｜hard_error 非空 %d"
      % (tot, unu, eight, nmat, nm, h5, hardfield))
print("闭合：八项 %d + 非材料 %d + 注记互斥 %d = %d ; unusable %d ; 差 %d"
      % (eight, nmat, nm, eight + nmat + nm, unu, eight + nmat + nm - unu))
if eight + nmat + nm != unu:
    raise SystemExit("闭合失败，不写库")

NEW = ("unusable %d 行（%.3f%%）= 八项 %d + 非材料 %d + 注记互斥 %d；八项 = 硬错误 %d + "
       "单位缺失 %d + 单位错写 %d + 序号连带 %d + 城市未知 %d + 无因 %d + 价格解析错 %d + "
       "源表印刷错 %d（互斥分桶，与本库同口径；逐期见 out\\信息价\\_gate\\逐期隔离与推断.csv）"
       % (unu, unu / tot * 100, eight, nmat, nm, hard, um, uw, sq, cu, nr, pp, sp))

old = q("select value from info_meta where key='quarantined_rows'")[0]
print("\n旧说明：%s" % old)
print("新说明：%s" % NEW)

if old == NEW:
    print("\n幂等：无需改动")
else:
    shutil.copy2(DB, DB + ".bak_infometa_quarantined_20261116")
    con.execute("update info_meta set value=? where key='quarantined_rows'", (NEW,))
    con.commit()
    print("\n已写库（备份 %s.bak_infometa_quarantined_20261116）" % os.path.basename(DB))

# 锚件里的 info_meta 一起同步（它由 gate_5nums 从库带出）
g = json.load(open(GATE, encoding="utf-8"))
if (g.get("info_meta") or {}).get("quarantined_rows") != NEW:
    shutil.copy2(GATE, GATE + ".bak_infometa2_20261116")
    g.setdefault("info_meta", {})["quarantined_rows"] = NEW
    json.dump(g, open(GATE, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("锚件 info_meta 已同步")
else:
    print("锚件 info_meta 已是最新")
con.close()
