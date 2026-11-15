# -*- coding: utf-8 -*-
"""按 Chief 2026-11-07 裁定：
   ① 撤掉 standard_registry 里的「借价口径」行（标准域与策略域混装）
   ② 三轴家底加 source_vendor，sjms 五库单列一组
   ③ 出「sjms 04/06 定额 ↔ 广联达 2004 序列」册级对照表（只对照，不借价）
"""
import os, re, csv, sqlite3, collections

OD = r"D:\dsh\计价软件\out"
SJ = r"C:\Users\admin\Documents\deepseek-harness\default-workspace\sjms-re\out\定额库.csv"
DB = os.path.join(OD, "gld.sqlite")

# ---------- sjms 侧家底 ----------
rows = list(csv.DictReader(open(SJ, encoding="utf-8-sig", newline="")))
by_lib = collections.defaultdict(list)
for r in rows:
    by_lib[(r.get("库") or "").strip()].append(r)

SJ_ROWS = []
pairs = [("az2005", "江西省安装工程消耗量定额及单位估价表(2004)", "04 安装"),
         ("zs2005", "江西省建筑装饰装修工程消耗量定额及统一基价表(2004)", "06 装饰"),
         ("tj2005", "江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)", "04 土建"),
         ("sz2006", "江西省市政工程预算定额及单位估价表(2006)", "06 市政"),
         ("yl2006", "江西省园林工程消耗量定额及单位估价表(2006)", "06 园林")]

con = sqlite3.connect(DB)
c = con.cursor()

def norm(s):
    s = re.sub(r"[（(][^）)]*[）)]", "", s)
    s = re.sub(r"[\s\u3000·・,，、；;:：\-—－/]+", "", s)
    return re.sub(r"[×*＊]", "x", s).strip()

p = print
p("## ① sjms 五库（vendor=sjms，独立一组）")
p("")
p("| sjms 库 | 定额版 | 行数 | 有基价 | 名称异常 |")
p("|---|---|---|---|---|")
for lib, rs in sorted(by_lib.items()):
    base = sum(1 for r in rs if (r.get("基价") or "0").strip() not in ("", "0"))
    bad = sum(1 for r in rs if not re.search(r"[\u4e00-\u9fff]", (r.get("名称") or "")))
    p("| %s | %s | %d | %d | %d |" % (lib, "04/06", len(rs), base, bad))

p("")
p("## ② 册级对照（只对照，不借价）")
p("")
p("| sjms 库 | 行数 | 广联达分册 | 广联达条 | 同编号 | 同编号率 | 归一化名称一致 | 名称一致率 | 可否对照 |")
p("|---|---|---|---|---|---|---|---|---|")
out_rows = []
for lib, book, note in pairs:
    rs = by_lib.get(lib, [])
    if not rs:
        continue
    sj = collections.defaultdict(list)
    for r in rs:
        sj[(r.get("编号") or "").strip()].append(r)
    g = c.execute("SELECT code, name FROM norm_item WHERE book=?", (book,)).fetchall()
    hit = [(a, b) for a, b in g if a in sj]
    nm = sum(1 for a, b in hit if any(norm(b) == norm(x.get("名称") or "") for x in sj[a]))
    ok = "可对照" if nm else "仅编号层"
    p("| %s | %d | %s | %d | %d | %.1f%% | %d | %.1f%% | %s |" % (
        lib, len(rs), book[:26], len(g), len(hit),
        100.0 * len(hit) / len(g) if g else 0, nm,
        100.0 * nm / len(hit) if hit else 0, ok))
    out_rows.append({"sjms库": lib, "sjms行数": len(rs), "sjms定额版": note,
                     "广联达分册": book, "广联达条数": len(g),
                     "同编号": len(hit),
                     "同编号率": "%.2f%%" % (100.0 * len(hit) / len(g) if g else 0),
                     "归一化名称一致": nm,
                     "名称一致率": "%.2f%%" % (100.0 * nm / len(hit) if hit else 0),
                     "结论": ok, "用途": "跨套对照，不借价"})

op = os.path.join(OD, "sjms_vs_gld2004_册级对照.csv")
with open(op, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(out_rows[0].keys()))
    w.writeheader()
    for r in out_rows:
        w.writerow(r)
p("")
p("写出 %s（%d 行）" % (op, len(out_rows)))

# ---------- 撤掉标准域里的借价行 ----------
n = c.execute("SELECT COUNT(*) FROM standard_registry WHERE domain='借价口径'").fetchone()[0]
p("")
p("## ③ standard_registry 中的『借价口径』行 = %d 行（应撤）" % n)
con.close()
