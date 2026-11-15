# -*- coding: utf-8 -*-
"""安装(2004) 口径差异取证：归一化全等 vs 前8字，各自多算/少算的样本。"""
import csv, re, sqlite3

SJ = r"C:\Users\admin\Documents\deepseek-harness\default-workspace\sjms-re\out\定额库.csv"
BOOK = "江西省安装工程消耗量定额及单位估价表(2004)"

sj = {}
for r in csv.DictReader(open(SJ, encoding="utf-8-sig", newline="")):
    c = (r.get("编号") or "").strip()
    if not c:
        continue
    try:
        bp = float(r.get("基价") or 0)
    except Exception:
        bp = 0.0
    sj[c] = {"名称": (r.get("名称") or "").strip(), "基价": bp}

def norm(s):
    s = re.sub(r"[（(][^）)]*[）)]", "", s)
    s = re.sub(r"[\s\u3000·・,，、；;:：\-—－/]+", "", s)
    return re.sub(r"[×*＊]", "x", s).strip()

c = sqlite3.connect(r"D:\dsh\计价软件\out\gld.sqlite")
rows = c.execute("SELECT code, name FROM norm_item WHERE book=?", (BOOK,)).fetchall()
c.close()

hit = [(a, b) for a, b in rows if a in sj]
p8 = [(a, b) for a, b in hit if b.strip()[:8] == sj[a]["名称"][:8]]
nm = [(a, b) for a, b in hit if norm(b) == norm(sj[a]["名称"])]
bor = [(a, b) for a, b in nm if sj[a]["基价"] > 0]
only_nm = [(a, b) for a, b in nm if b.strip()[:8] != sj[a]["名称"][:8]]
only_p8 = [(a, b) for a, b in p8 if norm(b) != norm(sj[a]["名称"])]

print("分册:", BOOK)
print("子目 %d，编号重合 %d，前8字 %d，归一化全等 %d，归一化全等且基价>0 %d" % (
    len(rows), len(hit), len(p8), len(nm), len(bor)))
print("仅归一化算进 %d 条；仅前8字算进 %d 条（归一化后被剔除）" % (len(only_nm), len(only_p8)))
print("")
print("【仅归一化算进】前 6 条（前8字因写法不同而漏掉的同一条）：")
for a, b in only_nm[:6]:
    print("  %-10s 广联达=%-36s sjms=%s" % (a, b[:34], sj[a]["名称"][:34]))
print("")
print("【仅前8字算进】前 6 条（归一化后被正确剔除的异名）：")
for a, b in only_p8[:6]:
    print("  %-10s 广联达=%-36s sjms=%s" % (a, b[:34], sj[a]["名称"][:34]))
