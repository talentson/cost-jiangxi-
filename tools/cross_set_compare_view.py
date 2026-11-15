# -*- coding: utf-8 -*-
"""跨套对照视图（只出对应关系与 sjms 侧分布，不出价差、不出取价）。
输出：
  out\跨套对照_同编号明细.csv   同编号两套的编号/名称/名称一致标志/sjms 侧基价三要素
  out\跨套对照_册级统计.csv     各册 同编号数/名称一致数/sjms 基价分布
"""
import os, re, csv, sqlite3, statistics, collections

OD = r"D:\dsh\计价软件\out"
SJ = r"C:\Users\admin\Documents\deepseek-harness\default-workspace\sjms-re\out\定额库.csv"
PAIRS = [
    ("az2005", "江西省安装工程消耗量定额及单位估价表(2004)"),
    ("zs2005", "江西省建筑装饰装修工程消耗量定额及统一基价表(2004)"),
]

def norm(s):
    s = re.sub(r"[（(][^）)]*[）)]", "", s)
    s = re.sub(r"[\s\u3000·・,，、；;:：\-—－/]+", "", s)
    return re.sub(r"[×*＊]", "x", s).strip()

sj = collections.defaultdict(list)
for r in csv.DictReader(open(SJ, encoding="utf-8-sig", newline="")):
    lib = (r.get("库") or "").strip()
    code = (r.get("编号") or "").strip()
    if not code:
        continue
    def f(k):
        try:
            return float((r.get(k) or "0").replace(",", ""))
        except Exception:
            return 0.0
    sj[(lib, code)].append({
        "名称": (r.get("名称") or "").strip(), "单位": (r.get("单位") or "").strip(),
        "基价": f("基价"), "人工": f("人工费"), "材料": f("材料费"), "机械": f("机械费"),
    })

con = sqlite3.connect(r"D:\dsh\计价软件\out\gld.sqlite")
c = con.cursor()
detail, stats = [], []
for lib, book in PAIRS:
    g = c.execute("SELECT code, name FROM norm_item WHERE book=?", (book,)).fetchall()
    hit = [(a, b) for a, b in g if (lib, a) in sj]
    base_vals = []
    nm_ok = 0
    for code, gname in hit:
        best = sj[(lib, code)][0]
        same = norm(gname) == norm(best["名称"])
        nm_ok += same
        if best["基价"] > 0:
            base_vals.append(best["基价"])
        detail.append({"sjms库": lib, "广联达分册": book, "编号": code,
                       "广联达名称": gname, "sjms名称": best["名称"],
                       "归一化名称一致": "是" if same else "否",
                       "sjms单位": best["单位"], "sjms基价": "%.2f" % best["基价"],
                       "sjms人工": "%.2f" % best["人工"], "sjms材料": "%.2f" % best["材料"],
                       "sjms机械": "%.2f" % best["机械"]})
    base_vals.sort()
    def q(p):
        if not base_vals:
            return 0.0
        i = min(len(base_vals) - 1, int(len(base_vals) * p))
        return base_vals[i]
    stats.append({"sjms库": lib, "广联达分册": book, "广联达条数": len(g), "同编号": len(hit),
                  "同编号率": "%.2f%%" % (100.0 * len(hit) / len(g) if g else 0),
                  "归一化名称一致": nm_ok,
                  "名称一致率": "%.2f%%" % (100.0 * nm_ok / len(hit) if hit else 0),
                  "sjms有基价": len(base_vals),
                  "基价最小": "%.2f" % (base_vals[0] if base_vals else 0),
                  "基价中位": "%.2f" % q(0.5), "基价最大": "%.2f" % (base_vals[-1] if base_vals else 0),
                  "口径声明": "跨套对照；广联达基价不在明文，价差不可算，不作取价依据"})
con.close()

op1 = os.path.join(OD, "跨套对照_同编号明细.csv")
with open(op1, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(detail[0].keys()))
    w.writeheader()
    for r in detail:
        w.writerow(r)
op2 = os.path.join(OD, "跨套对照_册级统计.csv")
with open(op2, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(stats[0].keys()))
    w.writeheader()
    for r in stats:
        w.writerow(r)

print("写出 %s（%d 行）" % (op1, len(detail)))
print("写出 %s（%d 行）" % (op2, len(stats)))
print("")
print("| sjms库 | 广联达分册 | 同编号 | 同编号率 | 名称一致率 | sjms基价 中位/区间 |")
print("|---|---|---|---|---|---|")
for r in stats:
    print("| %s | %s | %d | %s | %s | %s [%s–%s] |" % (
        r["sjms库"], r["广联达分册"][:24], r["同编号"], r["同编号率"], r["名称一致率"],
        r["基价中位"], r["基价最小"], r["基价最大"]))
