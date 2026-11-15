# -*- coding: utf-8 -*-
"""核 14,133 vs 14,136 的 3 条差：按编号去重 vs 按「库+编号」逐行。"""
import os, re, csv, sqlite3

SJ = r"C:\Users\admin\Documents\deepseek-harness\default-workspace\sjms-re\out\定额库.csv"
OD = r"D:\dsh\计价软件\out"
BOOKS = ["江西省安装工程消耗量定额及单位估价表(2004)",
         "江西省建筑装饰装修工程消耗量定额及统一基价表(2004)"]

rows_sj = list(csv.DictReader(open(SJ, encoding="utf-8-sig", newline="")))

def mk(name_rule="norm"):
    d = {}
    for r in rows_sj:
        c = (r.get("编号") or "").strip()
        if not c:
            continue
        try:
            bp = float(r.get("基价") or 0)
        except Exception:
            bp = 0.0
        d.setdefault(c, []).append({"名称": (r.get("名称") or "").strip(),
                                    "基价": bp, "库": (r.get("库") or "").strip()})
    return d

def norm(s):
    s = re.sub(r"[（(][^）)]*[）)]", "", s)
    s = re.sub(r"[\s\u3000·・,，、；;:：\-—－/]+", "", s)   # 注意：, 与 ， 都在
    return re.sub(r"[×*＊]", "x", s).strip()

sj = mk()
con = sqlite3.connect(os.path.join(OD, "gld.sqlite"))
c = con.cursor()
for book in BOOKS:
    g = c.execute("SELECT code, name FROM norm_item WHERE book=?", (book,)).fetchall()
    n = len(g)
    hit = [(a, b) for a, b in g if a in sj]
    # A. 按编号去重：任一 sjms 行满足
    A = [(a, b) for a, b in hit if any(norm(b) == norm(x["名称"]) for x in sj[a])]
    A_bp = [(a, b) for a, b in A if any(x["基价"] > 0 and norm(b) == norm(x["名称"]) for x in sj[a])]
    # B. 按「库+编号」逐行展开
    B = []
    for a, b in hit:
        for x in sj[a]:
            if norm(b) == norm(x["名称"]):
                B.append((a, b, x["库"], x["基价"]))
    B_bp = [t for t in B if t[3] > 0]
    print("== %s" % book[:24])
    print("   子目 %d，编号重合 %d" % (n, len(hit)))
    print("   A 按编号去重：归一化全等 %d，其中基价>0 %d" % (len(A), len(A_bp)))
    print("   B 按库+编号展开：归一化全等 %d，其中基价>0 %d（多出 %d 行是同一编号在多个 sjms 库各有一份）" % (
        len(B), len(B_bp), len(B) - len(A)))
    if len(B) != len(A):
        seen = set(a for a, _ in A)
        multi = [(a, b) for a, b in A if len([x for x in sj[a] if norm(b) == norm(x["名称"])]) > 1]
        print("   多库重复的编号 %d 个，例：%s" % (len(multi), [m[0] for m in multi[:6]]))
con.close()
