# -*- coding: utf-8 -*-
"""检查：给 join 加「库」维度后，正式口径（14,132 / 4,129）是否会变。
   广联达分册 → sjms 库 的期望映射见下；命中「错库」的算串库假阳性。
"""
import os, re, csv, sqlite3, collections

SJ = r"C:\Users\admin\Documents\deepseek-harness\default-workspace\sjms-re\out\定额库.csv"
OD = r"D:\dsh\计价软件\out"
L = []
def p(*a):
    s = " ".join(str(x) for x in a); L.append(s); print(s)

# 广联达分册 → 期望 sjms 库（按专业/年代）
EXPECT = {
    "江西省安装工程消耗量定额及单位估价表(2004)": {"az2005"},
    "江西省建筑装饰装修工程消耗量定额及统一基价表(2004)": {"zs2005", "tj2005"},
    "江西省市政工程预算定额及单位估价表(2006)": {"sz2006"},
    "江西省市政设施养护维修定额(2002)": {"sz2006"},
    "江西省园林工程消耗量定额及单位估价表(2006)": {"yl2006"},
    "江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)": {"tj2005", "zs2005"},
    "江西省人民防空工程预算定额(2013)": {"tj2005", "az2005"},
}

sj = {}
with open(SJ, "r", encoding="utf-8-sig", newline="") as f:
    for row in csv.DictReader(f):
        code = (row.get("编号") or "").strip()
        if not code:
            continue
        try:
            bp = float(row.get("基价") or 0)
        except Exception:
            bp = 0.0
        sj[code] = {"名称": (row.get("名称") or "").strip(), "基价": bp,
                    "库": (row.get("库") or "").strip()}

def norm(s):
    s = re.sub(r"[（(][^）)]*[）)]", "", s)
    s = re.sub(r"[\s\u3000·・,，、；;:：\-—－/]+", "", s)
    return re.sub(r"[×*＊]", "x", s).strip()

con = sqlite3.connect(os.path.join(OD, "gld.sqlite"))
c = con.cursor()
by_book = collections.defaultdict(list)
for book, code, name in c.execute("SELECT book, code, name FROM norm_item"):
    by_book[book].append((code, name))
con.close()

p("## 加「库」维度后，正式口径是否变化")
p("")
p("| 分册 | 正式可借 | 其中命中期望库 | 命中非期望库 | 非期望库明细 |")
p("|---|---|---|---|---|")
total_official = total_ok = total_bad = 0
for book, pairs in sorted(by_book.items()):
    exp = EXPECT.get(book)
    official = []
    for code, name in pairs:
        s = sj.get(code)
        if not s or s["基价"] <= 0:
            continue
        if norm(name) == norm(s["名称"]):
            official.append((code, s["库"]))
    if not official:
        continue
    if exp is None:
        p("| %s | %d | —（未定映射，不判） | — | — |" % (book[:22], len(official)))
        total_official += len(official)
        continue
    ok = [x for x in official if x[1] in exp]
    bad = [x for x in official if x[1] not in exp]
    total_official += len(official); total_ok += len(ok); total_bad += len(bad)
    detail = dict(collections.Counter(x[1] for x in bad)) if bad else {}
    p("| %s | %d | %d | **%d** | %s |" % (book[:22], len(official), len(ok), len(bad), detail))

p("")
p("- 可判分册的正式合计 = %d，其中命中期望库 %d，命中非期望库 **%d**" % (
    total_official, total_ok, total_bad))
p("- 结论：非期望库命中 %d 条为**串库假阳性**，若剔除，可借数应下调 %d 条。" % (total_bad, total_bad))
p("")
p("## 非期望库命中的抽样（前 10）")
n = 0
for book, pairs in sorted(by_book.items()):
    exp = EXPECT.get(book)
    if exp is None:
        continue
    for code, name in pairs:
        s = sj.get(code)
        if s and s["基价"] > 0 and norm(name) == norm(s["名称"]) and s["库"] not in exp:
            p("  %-10s 广联达(%-14s)=%-24s → sjms库=%s" % (code, book[:12], name[:22], s["库"]))
            n += 1
            if n >= 10:
                break
    if n >= 10:
        break

open(os.path.join(r"D:\dsh\计价软件\_recon", "join_lib_dim.txt"), "w", encoding="utf-8").write("\n".join(L))
p("\nwritten _recon/join_lib_dim.txt")
