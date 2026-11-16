# -*- coding: utf-8 -*-
"""核准：phb.des 全表、36/12 的区别、Cazde01.des 无汉字 10 行。只读。"""
import csv, io, os, re, sqlite3, sys
from collections import Counter
sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\sjms_quota.sqlite"
SRC = r"C:\Users\admin\Documents\deepseek-harness\default-workspace\sjms-re\out"
CJK = re.compile(r"[\u4e00-\u9fa5]")

c = sqlite3.connect("file:%s?mode=ro" % DB.replace("\\", "/"), uri=True)
c.row_factory = sqlite3.Row
q = lambda s, a=(): c.execute(s, a).fetchone()[0]

print("== phb.des ==")
print("  行数(库级) %d ｜ 库 %s ｜ 记录号 %s"
      % (q("select count(*) from quota where 文件='phb.des'"),
         dict(c.execute("select 库,count(*) from quota where 文件='phb.des' group by 1")),
         sorted({r[0] for r in c.execute("select distinct 记录号 from quota where 文件='phb.des'")})))
phb = [dict(r) for r in c.execute("select * from quota where 文件='phb.des'")]
zero = sum(1 for r in phb if (r["基价"] or 0) == 0)
nogarb = sum(1 for r in phb if not CJK.search(r["名称"] or ""))
print("  基价=0 的行 %d ｜ 名称不含汉字的行 %d ｜ 总 %d" % (zero, nogarb, len(phb)))
print("  记录级（文件+记录号）唯一数 %d"
      % q("select count(*) from (select distinct 文件,记录号 from quota where 文件='phb.des')"))

print("\n== 差异格的两种计数 ==")
keys_lib = [(r[0], r[1], r[2]) for r in c.execute(
    """select distinct 库,文件,记录号 from quota where 文件 in ('phb.des','szde08.des','szde07.des')
       and ifnull(基价,0)=0 and ifnull(人工费,0)=0 and ifnull(材料费,0)=0 and ifnull(机械费,0)=0
       and ifnull(其他,0)=0 and ifnull(主材,0)=0 and ifnull(设备,0)=0""")]
print("  七项全 0 且文件∈{phb,szde08,szde07} 的库级行 %d" % len(keys_lib))
print("  其中按 (文件,记录号) 去重后 %d 个记录" % len({(k[1], k[2]) for k in keys_lib}))
print("  按文件分布：", dict(Counter(k[1] for k in keys_lib)))
print("  按文件+记录号：", sorted({(k[1], k[2]) for k in keys_lib}))

print("\n== Cazde01.des ==")
rows = [dict(r) for r in c.execute("select * from quota where 文件='Cazde01.des'")]
print("  行数 %d" % len(rows))
bad = [r for r in rows if not CJK.search(r["名称"] or "")]
print("  名称不含汉字 %d 行" % len(bad))
for r in bad[:12]:
    print("    %s rec%-4s 编号=%-8s 单位=%-4s 基价=%-10s 系数=%-6s 名称=%r"
          % (r["库"], r["记录号"], r["编号"], r["单位"], r["基价"], r["单位系数"], (r["名称"] or "")[:60]))
c.close()

print("\n== 语料原文对照（Cazde01.des）==")
n = 0
with io.open(os.path.join(SRC, "定额库.csv"), encoding="utf-8-sig", newline="") as fh:
    for r in csv.DictReader(fh):
        if r["文件"] == "Cazde01.des" and not CJK.search(r["名称"] or ""):
            print("    rec%-4s 编号=%-8s 基价=%-8s 名称=%r" % (r["记录号"], r["编号"], r["基价"], (r["名称"] or "")[:60]))
            n += 1
            if n >= 8:
                break
print("  （语料原文同形 → 说明不是入库时损坏）" if n else "  （语料里没有同形行）")
