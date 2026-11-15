# -*- coding: utf-8 -*-
"""检查 sjms 编号是否跨库重复（若重复，按编号单键 join 会串库）。"""
import os, csv, collections, sqlite3

SJ = r"C:\Users\admin\Documents\deepseek-harness\default-workspace\sjms-re\out\定额库.csv"
OD = r"D:\dsh\计价软件\out"
L = []
def p(*a):
    s = " ".join(str(x) for x in a); L.append(s); print(s)

rows = list(csv.DictReader(open(SJ, encoding="utf-8-sig", newline="")))
p("sjms 行数 = %d" % len(rows))
p("字段 = %s" % list(rows[0].keys()))

by_code = collections.defaultdict(list)
for r in rows:
    by_code[(r.get("编号") or "").strip()].append(r)
dup = {k: v for k, v in by_code.items() if len(v) > 1}
p("唯一编号 = %d，重复编号 = %d（涉及行 %d）" % (len(by_code), len(dup), sum(len(v) for v in dup.values())))

# 重复里名称不同的（真串库）
diff = {k: v for k, v in dup.items() if len(set((x.get("名称") or "").strip() for x in v)) > 1}
p("重复编号中『名称不止一种』= %d" % len(diff))
p("")
p("样例（编号 → [(库,名称)]）：")
for k in list(diff)[:6]:
    p("  %-10s %s" % (k, [(x.get("库", ""), (x.get("名称") or "")[:22]) for x in diff[k]]))

# 库分布
libs = collections.Counter(r.get("库", "") for r in rows)
p("")
p("sjms 库分布：%s" % dict(libs))

# 广联达 2004 安装 重合里，有多少编号在 sjms 有多条
con = sqlite3.connect(os.path.join(OD, "gld.sqlite"))
c = con.cursor()
for book in ["江西省安装工程消耗量定额及单位估价表(2004)",
             "江西省建筑装饰装修工程消耗量定额及统一基价表(2004)"]:
    codes = [r[0] for r in c.execute("SELECT code FROM norm_item WHERE book=?", (book,))]
    multi = [x for x in codes if len(by_code.get(x, [])) > 1]
    p("")
    p("%s：子目 %d，编号重合 %d，其中 sjms 同编号多条 %d" % (
        book[:24], len(codes), sum(1 for x in codes if x in by_code), len(multi)))
    ex = [x for x in multi if x in diff][:3]
    for x in ex:
        g = c.execute("SELECT name FROM norm_item WHERE book=? AND code=? LIMIT 1", (book, x)).fetchone()
        p("   %-10s 广联达=%-24s sjms=%s" % (x, (g[0] or "")[:22],
                                            [(y.get("库", ""), (y.get("名称") or "")[:18]) for y in diff[x]]))
con.close()
open(os.path.join(r"D:\dsh\计价软件\_recon", "sjms_dupcode.txt"), "w", encoding="utf-8").write("\n".join(L))
p("\nwritten _recon/sjms_dupcode.txt")
