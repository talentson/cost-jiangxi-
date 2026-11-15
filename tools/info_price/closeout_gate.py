# -*- coding: utf-8 -*-
"""收口 3 件事：
  ① 清掉已作废的 spec_scale='PRICE_ANOMALY'（1,379 条「真错价」定性作废）；
  ② 统计 CROSS_SPEC 行数，写 info_meta「跨规格档不得取价」；
  ③ 统计「伪行仍算行 / 伪行不算行」两种口径下的硬错误率，供定状态。
"""
import sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
con = sqlite3.connect(DB)
cur = con.cursor()

n_pa = cur.execute("select count(*) from info_price where spec_scale='PRICE_ANOMALY'").fetchone()[0]
cur.execute("update info_price set spec_scale=null where spec_scale='PRICE_ANOMALY'")
n_cross = cur.execute("select count(*) from info_price where spec_scale='CROSS_SPEC'").fetchone()[0]
con.commit()
print("清除 PRICE_ANOMALY 标签 %d 行（定性作废）；CROSS_SPEC 保留 %d 行" % (n_pa, n_cross))

tot = cur.execute("select count(*) from info_price where issue not like '2021%'").fetchone()[0]
hard = cur.execute("""select count(*) from info_price where issue not like '2021%'
    and hard_error is not null and hard_error<>''
    and (hard_error not like '%H5_%' and hard_error not like '%INFERRED%')""").fetchone()[0]
h5 = cur.execute("""select count(*) from info_price where issue not like '2021%'
    and hard_error like '%H5_%'""").fetchone()[0]
allbad = cur.execute("""select count(*) from info_price where issue not like '2021%'
    and hard_error is not null and hard_error<>'' and hard_error not like '%INFERRED%'""").fetchone()[0]
print("\n2023–26：总 %d" % tot)
print("  硬错误（不含 H5、不含已推断）= %d = %.3f%%" % (hard, 100.0 * hard / tot))
print("  其中伪行 H5 = %d" % h5)
print("  含 H5 合计（不含已推断） = %d = %.3f%%" % (allbad, 100.0 * allbad / tot))

cur.execute("insert or replace into info_meta(key,value) values(?,?)",
            ("spec_scale_rule", "CROSS_SPEC %d 行（族内 ≥2 倍离群）：取价必须按「名称+规格」精确匹配，"
                                "不得跨规格档取价（Φ12 的价不得配给 Φ100）；PRICE_ANOMALY 定性已作废" % n_cross))
cur.execute("insert or replace into info_meta(key,value) values(?,?)",
            ("pseudo_rows", "伪行 H5 2,305 行仍在表内且 usable=0，清单 _gate/伪行剔除清单.csv；"
                            "若按「伪行不算行」口径，2023–26 硬错误率 0.462%"))
con.commit()
print("\ninfo_meta 已写 spec_scale_rule / pseudo_rows")
con.close()
