# -*- coding: utf-8 -*-
"""按 01 §20.5 现行规则集，量化「去括号」风险，并试「括号内容感知」窄修。

三层口径：
  A 现行（去全/半角括号内容，七条规则）
  B 不去括号（其余六条不变）
  C 窄修：去括号后若两侧括号内容不等且属于「参数类」，则否决
"""
import re, csv, sqlite3, collections

SJ = r"C:\Users\admin\Documents\deepseek-harness\default-workspace\sjms-re\out\定额库.csv"
OD = r"D:\dsh\计价软件\out"
BOOKS = ["江西省安装工程消耗量定额及单位估价表(2004)",
         "江西省建筑装饰装修工程消耗量定额及统一基价表(2004)"]

BR = re.compile(r"[（(]([^）)]*)[）)]")
PUNC = "·・,，、；;:：-—－/"
UNIT = re.compile(r"^(第.{1,4}册|[\d.]+\s*(套|m2|m3|m²|m³|m|mm|km|t|kg|个|根|樘|座|组|台|块|10m2|10m3|100m2|100m3|100m|10套|束|片|处|系统|次))$")
COEF = re.compile(r"(人工费|系数|子目|定额|乘)")
PARAM = re.compile(r"(运距|规格|层|高度|深度|直径|管径|桩径|厚|宽|长|截面|吨位|重量|以内|以下|以上|内$|外$)")

def base(s, drop_bracket=True):
    brs = BR.findall(s) if drop_bracket else []
    if drop_bracket:
        s = BR.sub("", s)
    s = re.sub(r"[\s\u3000]+", "", s)
    s = re.sub("[" + re.escape(PUNC) + "]+", "", s)
    s = re.sub(r"[×*＊]", "x", s).strip()
    return s, brs

def classify(brs):
    if not brs:
        return ""
    tags = []
    for b in brs:
        if UNIT.match(b.strip()):
            tags.append("册号/单位")
        elif COEF.search(b):
            tags.append("系数说明")
        elif PARAM.search(b):
            tags.append("参数类")
        else:
            tags.append("其他")
    return "/".join(tags)

sj = {}
for r in csv.DictReader(open(SJ, encoding="utf-8-sig", newline="")):
    c = (r.get("编号") or "").strip()
    if not c:
        continue
    try:
        bp = float(r.get("基价") or 0)
    except Exception:
        bp = 0.0
    sj.setdefault(c, []).append({"名称": (r.get("名称") or "").strip(), "基价": bp,
                                 "库": (r.get("库") or "").strip()})

con = sqlite3.connect(r"D:\dsh\计价软件\out\gld.sqlite")
tot = collections.Counter()
risk_rows = []
for book in BOOKS:
    g = con.execute("SELECT code, name FROM norm_item WHERE book=?", (book,)).fetchall()
    hit = [(a, b) for a, b in g if a in sj]
    A = B = C = 0
    for a, b in hit:
        for x in sj[a]:
            na, bra = base(b, True)
            nx, brx = base(x["名称"], True)
            if na != nx:
                continue
            A += 1
            # B：不去括号
            nb, _ = base(b, False)
            nbx, _ = base(x["名称"], False)
            if nb == nbx:
                B += 1
                break
            # 依赖去括号才成立 → 看括号内容
            ca, cx = [t.strip() for t in bra], [t.strip() for t in brx]
            same = set(ca) == set(cx)
            cat = classify(ca + cx)
            kinds = set(cat.split("/")) if cat else set()
            risky = (not same) and ("参数类" in kinds or "其他" in kinds)
            if not risky:
                C += 1
            else:
                risk_rows.append({"分册": book[:22], "编号": a,
                                  "广联达": b, "sjms": x["名称"],
                                  "括号分类": cat, "基价": x["基价"]})
            break
    print("%s\n  A 现行=%-6d B 不去括号=%-6d 依赖去括号=%d  窄修C=%-6d 拦下=%d" % (
        book[:26], A, B, A - B, C, A - C))
    tot["A"] += A; tot["B"] += B; tot["C"] += C
print("\n合计 A=%d B=%d 依赖去括号=%d 窄修C=%d 拦下=%d" % (
    tot["A"], tot["B"], tot["A"] - tot["B"], tot["C"], tot["A"] - tot["C"]))
print("拦下样例:")
for r in risk_rows[:8]:
    print("  %-10s %-34s | %-34s [%s]" % (r["编号"], r["广联达"][:32], r["sjms"][:32], r["括号分类"]))

op = r"D:\dsh\计价软件\out\借价_去括号风险_按01规则.csv"
with open(op, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["分册", "编号", "广联达", "sjms", "括号分类", "基价"])
    w.writeheader()
    for r in risk_rows:
        w.writerow(r)
print("\n写出", op, len(risk_rows), "行")
con.close()
