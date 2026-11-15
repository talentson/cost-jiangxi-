# -*- coding: utf-8 -*-
"""在 §20.5 规则集下：定位 A4-207 类「两侧括号都非空且不等」的参数型风险，给出精确否决规则。"""
import re, csv, sqlite3

SJ = r"C:\Users\admin\Documents\deepseek-harness\default-workspace\sjms-re\out\定额库.csv"
OD = r"D:\dsh\计价软件\out"
BOOKS = ["江西省安装工程消耗量定额及单位估价表(2004)",
         "江西省建筑装饰装修工程消耗量定额及统一基价表(2004)"]
BR = re.compile(r"[（(]([^）)]*)[）)]")
PUNC = "·・,，、；;:：-—－/"
PARAM = re.compile(r"(运距|层数|层$|高度|深度|直径|管径|桩径|厚度|重量|吨位|km|m2|m3|以内|以下|以上)")

def norm(s, drop=True):
    s2 = BR.sub("", s) if drop else s
    s2 = re.sub(r"[\s\u3000]+", "", s2)
    s2 = re.sub("[" + re.escape(PUNC) + "]+", "", s2)
    return re.sub(r"[×*＊]", "x", s2).strip()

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

con = sqlite3.connect(os.path.join(OD, "gld.sqlite")) if False else sqlite3.connect(r"D:\dsh\计价软件\out\gld.sqlite")
both, one = [], []
for book in BOOKS:
    for a, b in con.execute("SELECT code,name FROM norm_item WHERE book=?", (book,)).fetchall():
        if a not in sj:
            continue
        for x in sj[a]:
            if norm(b) != norm(x["名称"]):
                continue
            if norm(b, False) == norm(x["名称"], False):
                break  # 不依赖去括号
            ca = [t.strip() for t in BR.findall(b)]
            cx = [t.strip() for t in BR.findall(x["名称"])]
            if ca and cx and set(ca) != set(cx):
                both.append((book, a, b, x["名称"], ca, cx))
            else:
                one.append((book, a, b, x["名称"], ca, cx))
            break
con.close()

print("依赖去括号才成立的配对：两侧括号都非空且不等 = %d；单侧有括号 = %d" % (len(both), len(one)))
print("")
print("【两侧括号都非空且不等】(需要逐条判)")
for t in both[:20]:
    print("  %-10s 广联达=%-40s %s| sjms=%s %s" % (t[1], t[2][:38], t[4], t[3][:38], t[5]))
print("")
print("【A4-207 专项】")
con = sqlite3.connect(r"D:\dsh\计价软件\out\gld.sqlite")
for book in BOOKS:
    r = con.execute("SELECT name FROM norm_item WHERE book=? AND code='A4-207'", (book,)).fetchone()
    if r:
        print("  广联达(%s): %s" % (book[:12], r[0]))
        print("  sjms:", [x["名称"] for x in sj.get("A4-207", [])])
con.close()
