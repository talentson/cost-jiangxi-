# -*- coding: utf-8 -*-
"""验证文档里「漏掉半角逗号只能复现 2,549」这句是否属实。"""
import re, csv, sqlite3

SJ = r"C:\Users\admin\Documents\deepseek-harness\default-workspace\sjms-re\out\定额库.csv"
BOOK = "江西省安装工程消耗量定额及单位估价表(2004)"

def norm_with(s, chars):
    s = re.sub(r"[（(][^）)]*[）)]", "", s)                       # 去括号
    s = re.sub(r"[\s\u3000]+", "", s)                             # 空白
    s = re.sub("[" + re.escape(chars) + "]+", "", s)              # 标点集
    return re.sub(r"[×*＊]", "x", s).strip()

FULL = "·・,，、；;:：-—－/"          # 含半角逗号
NOC  = "·・，、；;:：-—－/"          # 漏掉半角逗号（文档修正前）

sj = {}
for r in csv.DictReader(open(SJ, encoding="utf-8-sig", newline="")):
    c = (r.get("编号") or "").strip()
    if not c:
        continue
    try:
        bp = float(r.get("基价") or 0)
    except Exception:
        bp = 0.0
    sj.setdefault(c, []).append({"名称": (r.get("名称") or "").strip(), "基价": bp})

con = sqlite3.connect(r"D:\dsh\计价软件\out\gld.sqlite")
g = con.execute("SELECT code, name FROM norm_item WHERE book=?", (BOOK,)).fetchall()
con.close()
hit = [(a, b) for a, b in g if a in sj]

for label, chars in [("含半角逗号（正确规则）", FULL), ("漏半角逗号（文档修正前）", NOC)]:
    n = 0
    nb = 0
    for a, b in hit:
        for x in sj[a]:
            if norm_with(b, chars) == norm_with(x["名称"], chars):
                n += 1
                if x["基价"] > 0:
                    nb += 1
                break
    print("%-26s 归一化全等 %-6d 其中基价>0 %d" % (label, n, nb))
print("子目 %d，编号重合 %d" % (len(g), len(hit)))
