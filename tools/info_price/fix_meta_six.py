# -*- coding: utf-8 -*-
"""按 Chief 实测终值覆盖 info_meta 6 条（只改 info_meta，不动行数据）。"""
import sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
NEW = {
    "2021_06_two_levels": "期级 PENDING（245/6,588=3.719%）；池级已核：景德镇市本级 176 行、"
                          "可用 166、不可用 10（5.68%）；表-05 可出但表头须并列写「期级 PENDING」",
    "ocr_repair_2021_06": "OCR 回填已撤销（可回填 0 行：85 条中 76 条为斜杠串、9 条同价），"
                          "price_src='OCR_REPAIR' 0 行",
    "hard_gate_all": "全库硬错误 2930/271505=1.079%（H1/H2/H3 为准入分子；hard_error 字段非空 5234）",
    "hard_gate_2021": "2021 八期硬错误 1945/58267=3.338%（OCR 管线，单位漏读为主）",
    "hard_gate_2023_26": "2023–26 硬错误 985/213238=0.462%（准入口径）；未处置硬错误 0 行",
    "hard_gate_two_numbers": "2023–26 准入硬错误率 0.462%%（伪行 H5 已在分子外，不再单列隔离前/后两值）",
}
con = sqlite3.connect(DB)
cur = con.cursor()
for k, v in NEW.items():
    old = cur.execute("select value from info_meta where key=?", (k,)).fetchone()
    cur.execute("insert or replace into info_meta(key,value) values(?,?)", (k, v))
    print("  %-22s 旧：%s" % (k, (old[0][:60] + "…") if old else "（无）"))
con.commit()
print("\n覆盖后：")
for k in NEW:
    print("  %-22s %s" % (k, cur.execute("select value from info_meta where key=?", (k,)).fetchone()[0]))
print("\n自查：usable=1 且 review_flag='INFERRED_PENDING' = %d（应为 0）"
      % cur.execute("""select count(*) from info_price where usable=1 and review_flag='INFERRED_PENDING'""").fetchone()[0])
print("推断行 usable 分布：", dict(cur.execute("""select usable,count(*) from info_price
        where unit_src='推断·同名唯一' group by usable""").fetchall()))
print("推断行 suspect_reason 分布：", dict(cur.execute("""select ifnull(suspect_reason,'(空)'),count(*) from info_price
        where unit_src='推断·同名唯一' group by 1""").fetchall()))
con.close()
