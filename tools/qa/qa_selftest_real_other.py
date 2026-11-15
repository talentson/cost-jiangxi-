# -*- coding: utf-8 -*-
"""负向用例：往 real_other 副本塞回 13 条伪行，证明新门禁的谓词真能抓到（不是只在正样本上通过）。"""
import os
import shutil
import sqlite3
import sys

SRC = r"D:\dsh\计价软件\out\gld_derived.sqlite"
CP = r"D:\dsh\计价软件\_tmp\gld_derived_negative.sqlite"
PRED = ("""select count(*) from real_other
           where coalesce(seq,'') like '注%' or coalesce(name,'') like '注%'
              or coalesce(seq,'')||coalesce(name,'')||coalesce(note,'') like '%此处不汇总%'""")

shutil.copyfile(SRC, CP)
c = sqlite3.connect(CP)
roads = [r[0] for r in c.execute("select distinct road from real_other")]
print("副本 %s，%d 路，原始行 %d" % (CP, len(roads), c.execute("select count(*) from real_other").fetchone()[0]))
print("塞入前伪行 =", c.execute(PRED).fetchone()[0])

NOTE = "注：材料（工程设备）暂估单价进入清单项目综合单价，此处不汇总。"
for r in roads:                                    # 复现历史上的脏法：伪行只进 seq 列
    c.execute("insert into real_other(road,seq,name,amount,settle_amount,note,page) values(?,?,?,?,?,?,?)",
              (r, NOTE, "", None, None, "", 99))
c.commit()
n = c.execute(PRED).fetchone()[0]
tot = c.execute("select count(*) from real_other").fetchone()[0]
c.close()
print("塞入后：总行 %d，伪行 %d" % (tot, n))
ok = n == len(roads) and tot == 104 + len(roads)
print("NEGATIVE_CASE=%s（期望伪行=%d，实得=%d）" % ("PASS" if ok else "FAIL", len(roads), n))
os.remove(CP)
sys.exit(0 if ok else 1)
