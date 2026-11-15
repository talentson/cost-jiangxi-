# -*- coding: utf-8 -*-
"""只读核算：6 行「单位 T/t 而单价<100」若隔离，§2.2 结构与各期状态怎么变（不写库）。

分类口径（待用户拍板，这里只算数）：
  PRICE_PARSE_ERR  5 行（203218、217858、218835、527592、211037）解析错价
  SOURCE_PRINT_ERR 1 行（533030）源表印错
"""
import sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
IDS = [203218, 217858, 218835, 527592, 211037, 533030]
SRC_PRINT = {533030}
con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
q = lambda s, a=(): con.execute(s, a).fetchone()[0]

print("== 6 行现状 ==")
for i in IDS:
    r = con.execute("""select id,period,page,name,ifnull(spec,'') spec,unit,price,ifnull(unit_norm,'') un,
                       ifnull(price_norm,0) pn,usable,ifnull(suspect_reason,'') sr,ifnull(unit_src,'') us
                       from info_price where id=?""", (i,)).fetchone()
    if not r:
        print("   id %s 不存在" % i); continue
    print("   %s %-8s p%-4s %-16s 单位%-3r 价%-9s 归一 %-9.2f usable=%s 原因=%-10s 单位源=%s | %s"
          % (r["id"], r["period"], r["page"], r["name"][:16], r["unit"], r["price"], r["pn"],
             r["usable"], r["sr"] or "-", r["us"] or "-",
             "SOURCE_PRINT_ERR" if r["id"] in SRC_PRINT else "PRICE_PARSE_ERR"))

tot = q("select count(*) from info_price")
u1 = q("select count(*) from info_price where usable=1")
u0 = q("select count(*) from info_price where usable=0")
he = q("""select count(*) from info_price where ifnull(hard_error,'')<>''
          and (hard_error like 'H1_%' or hard_error like 'H2_%' or hard_error like 'H3_%')""")
note = q("select count(*) from info_price where hard_error like '%H5_NOTE_MISREAD%'")
ov = q("""select count(*) from info_price where hard_error like '%H3_%' and hard_error like '%H5_%'""")
um = q("""select count(*) from info_price where usable=0 and ifnull(hard_error,'')=''
          and suspect_reason='UNIT_MISSING'""")
uw = q("""select count(*) from info_price where usable=0 and ifnull(hard_error,'')=''
          and suspect_reason='UNIT_WRONG'""")
sq = q("""select count(*) from info_price where usable=0 and ifnull(hard_error,'')=''
          and suspect_reason='序号连带列错位'""")
cu = q("""select count(*) from info_price where usable=0 and ifnull(hard_error,'')=''
          and suspect_reason='CITY_UNKNOWN'""")
nr = q("""select count(*) from info_price where usable=0 and ifnull(hard_error,'')=''
          and ifnull(suspect_reason,'')=''""")
print("\n== 现在 ==")
print("   行 %d｜usable=1 %d｜usable=0 %d" % (tot, u1, u0))
print("   六项 %d = 硬错误 %d + 单位缺失 %d + 单位错写 %d + 序号 %d + 城市 %d + 无因 %d"
      % (he + um + uw + sq + cu + nr, he, um, uw, sq, cu, nr))
print("   注记 %d、重叠 %d → 恒等式 %d" % (note, ov, he + um + uw + sq + cu + nr + note - ov))

n_parse = sum(1 for i in IDS if i not in SRC_PRINT)
n_print = len(IDS) - n_parse
print("\n== 隔离后（若用户拍板）==")
print("   usable=1 %d → %d；usable=0 %d → %d" % (u1, u1 - len(IDS), u0, u0 + len(IDS)))
six2 = he + um + uw + sq + cu + nr + len(IDS)
print("   六项 %d → %d（新增 PRICE_PARSE_ERR %d + SOURCE_PRINT_ERR %d）" % (
    he + um + uw + sq + cu + nr, six2, n_parse, n_print))
print("   恒等式校验：%d + %d − %d = %d（应等于新的 unusable %d）" % (six2, note, ov, six2 + note - ov, u0 + len(IDS)))
print("   硬错误分子（准入）不变 %d → 各期 hard_pct 不变；新增两类不计入准入分子" % he)

print("\n== 受影响期次 ==")
for r in con.execute("""select period, count(*) c from info_price where id in (%s) group by period
                        order by period""" % ",".join("?" * len(IDS)), IDS):
    n = q("select count(*) from info_price where period=?", (r["period"],))
    uu = q("select count(*) from info_price where period=? and usable=0", (r["period"],))
    print("   %-8s 新增 %d 行｜该期行 %d｜unusable %d → %d（%.3f%% → %.3f%%）"
          % (r["period"], r["c"], n, uu, uu + r["c"], 100.0 * uu / n, 100.0 * (uu + r["c"]) / n))
con.close()
