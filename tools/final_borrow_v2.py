# -*- coding: utf-8 -*-
"""§20.5 修订 v2：补「括号否决规则」后的最终可借数。
否决条件：去括号后两侧匹配，但两侧括号都非空且内容不等（规格/参数不同）→ 剔除。
Φ 视为等价（(20圆管) vs (Φ20圆管) 是同一物）。
"""
import re, csv, sqlite3, collections

SJ = r"C:\Users\admin\Documents\deepseek-harness\default-workspace\sjms-re\out\定额库.csv"
BOOKS = ["江西省安装工程消耗量定额及单位估价表(2004)",
         "江西省建筑装饰装修工程消耗量定额及统一基价表(2004)"]
BR = re.compile(r"[（(]([^）)]*)[）)]")
PUNC = "·・,，、；;:：-—－/"

def norm(s):
    s = BR.sub("", s)
    s = re.sub(r"[\s\u3000]+", "", s)
    s = re.sub("[" + re.escape(PUNC) + "]+", "", s)
    return re.sub(r"[×*＊]", "x", s).strip()

def brset(s):
    return set(re.sub(r"^[ΦφØ]", "", t.strip()) for t in BR.findall(s))

def veto(b, s):
    ca, cs = brset(b), brset(s)
    return bool(ca) and bool(cs) and ca != cs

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
tot = collections.Counter()
rejected = []
for book in BOOKS:
    g = con.execute("SELECT code,name FROM norm_item WHERE book=?", (book,)).fetchall()
    ok = 0
    ok_bp = 0
    for a, b in g:
        if a not in sj:
            continue
        matched = [x for x in sj[a] if norm(b) == norm(x["名称"])]
        if not matched:
            continue
        x = matched[0]
        if veto(b, x["名称"]):
            rejected.append((book[:20], a, b, x["名称"]))
            continue
        ok += 1
        if x["基价"] > 0:
            ok_bp += 1
    print("%s\n  修订 v2：归一化全等且未被否决 %-6d，其中基价>0 %-6d" % (book[:26], ok, ok_bp))
    tot["ok"] += ok; tot["bp"] += ok_bp

print("\n合计：未否决 %d，其中基价>0 = %d（正式数）" % (tot["ok"], tot["bp"]))
print("被否决 %d 条：" % len(rejected))
for r in rejected:
    print("  %-10s %-30s | %s" % (r[1], r[2][:28], r[3][:28]))
con.close()
