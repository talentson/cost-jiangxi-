# -*- coding: utf-8 -*-
"""回应 Chief 两处质疑：
  ① gld.sqlite 到底有没有索引/触发器
  ② 「可借 15,479 条」与「名称一致率 65.1%」能否同时成立（收紧口径重算）
"""
import os, re, csv, sqlite3, collections

OD = r"D:\dsh\计价软件\out"
DB = os.path.join(OD, "gld.sqlite")
SJ = r"C:\Users\admin\Documents\deepseek-harness\default-workspace\sjms-re\out\定额库.csv"
L = []
def p(*a):
    s = " ".join(str(x) for x in a); L.append(s); print(s)

# ---------- ① 索引 ----------
p("########## ① gld.sqlite 索引/触发器实测")
con = sqlite3.connect(DB)
c = con.cursor()
objs = c.execute("SELECT type, name, tbl_name FROM sqlite_master WHERE type IN ('index','trigger','view') ORDER BY type, name").fetchall()
p("  sqlite_master 中 index/trigger/view 记录数 = %d" % len(objs))
for t, n, tb in objs:
    p("    %-8s %-30s on %s" % (t, n, tb))
p("  文件大小 = %d B" % os.path.getsize(DB))
tabs = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
p("  表数 = %d: %s" % (len(tabs), tabs))
p("")
p("  逐表 PRAGMA index_list：")
for t in tabs:
    il = c.execute("PRAGMA index_list(%s)" % t).fetchall()
    p("    %-12s 索引=%d %s" % (t, len(il), il if il else ""))
p("")
p("  查询计划（验证是否全表扫）：")
for q in ["SELECT COUNT(*) FROM norm_item WHERE code='1-1'",
          "SELECT COUNT(*) FROM norm_item WHERE book='江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)'"]:
    plan = c.execute("EXPLAIN QUERY PLAN " + q).fetchall()
    p("    %-60s -> %s" % (q[:58], [r[-1] for r in plan]))

# ---------- ② 名称一致率 vs 可借基价 ----------
p("")
p("########## ② 「可借基价」与「名称一致率」能否同时成立")
sj = {}
if os.path.exists(SJ):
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
                        "单位": (row.get("单位") or "").strip(), "库": row.get("库", "")}

def norm(s):
    """名称归一：去空格/全角空格/括号内容/标点，只保留汉字数字字母"""
    s = re.sub(r"[（(][^）)]*[）)]", "", s)
    s = re.sub(r"[\s\u3000·・,，、；;:：\-—－/]+", "", s)
    s = re.sub(r"[×*＊]", "x", s)
    return s.strip()

rows = []
for book in ["江西省安装工程消耗量定额及单位估价表(2004)",
             "江西省建筑装饰装修工程消耗量定额及统一基价表(2004)"]:
    items = c.execute("SELECT code, name FROM norm_item WHERE book=?", (book,)).fetchall()
    if not items:
        continue
    n = len(items)
    hit = [(code, name) for code, name in items if code in sj]
    exact = sum(1 for code, name in hit if name.strip() == sj[code]["名称"])
    pre8 = sum(1 for code, name in hit if name.strip()[:8] == sj[code]["名称"][:8])
    pre4 = sum(1 for code, name in hit if name.strip()[:4] == sj[code]["名称"][:4])
    nrm = sum(1 for code, name in hit if norm(name) == norm(sj[code]["名称"]))
    nrm_head = sum(1 for code, name in hit if norm(name)[:8] == norm(sj[code]["名称"])[:8])
    base = sum(1 for code, name in hit if sj[code]["基价"] > 0)
    base_strict = sum(1 for code, name in hit
                      if sj[code]["基价"] > 0 and norm(name) == norm(sj[code]["名称"]))
    rows.append({"book": book, "n": n, "hit": len(hit), "exact": exact,
                 "pre8": pre8, "pre4": pre4, "nrm": nrm, "nrm_head": nrm_head,
                 "base": base, "base_strict": base_strict})
    p("")
    p("  == %s" % book)
    p("     明文子目 %d；编号重合 %d（%.1f%%）" % (n, len(hit), 100.0 * len(hit) / n))
    p("     名称口径：完全相同 %d（%.1f%%）｜前8字相同 %d（%.1f%%）｜前4字相同 %d（%.1f%%）｜归一化后全等 %d（%.1f%%）｜归一化前8字 %d（%.1f%%）" % (
         exact, 100.0 * exact / len(hit), pre8, 100.0 * pre8 / len(hit),
        pre4, 100.0 * pre4 / len(hit), nrm, 100.0 * nrm / len(hit), nrm_head, 100.0 * nrm_head / len(hit)))
    p("     可借基价（仅编号）%d（%.1f%%）；**收紧后（编号+归一化名称全等）%d（%.1f%%）**" % (
        base, 100.0 * base / n, base_strict, 100.0 * base_strict / n))
    # 抽样不匹配
    bad = [(code, name, sj[code]["名称"]) for code, name in hit if norm(name) != norm(sj[code]["名称"])]
    p("     名称不匹配抽样 5 条：")
    for code, g, s in bad[:5]:
        p("       %-10s 广联达=%-28s sjms=%s" % (code, g[:26], s[:26]))

con.close()
open(os.path.join(r"D:\dsh\计价软件\_recon", "chief_check.txt"), "w", encoding="utf-8").write("\n".join(L))
p("\nwritten _recon/chief_check.txt")
