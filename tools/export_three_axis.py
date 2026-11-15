# -*- coding: utf-8 -*-
"""三轴家底清单 v2（Chief 2026-11-07：加 source_vendor；sjms 五库单列一组）。
纪律：每行都写明 vendor 与版本；跨套只对照、不借价。
"""
import os, re, csv, glob, sqlite3, collections

DB_ROOT = r"D:\Program Files\Glodon\数据库30.0\江西"
OD = r"D:\dsh\计价软件\out"
SJCSV = r"C:\Users\admin\Documents\deepseek-harness\default-workspace\sjms-re\out\定额库.csv"
L = []
def p(*a):
    s = " ".join(str(x) for x in a); L.append(s); print(s)

def parse_meta(path):
    d = open(path, "rb").read().decode("gbk", "replace").replace("<em>", "").replace("</em>", "")
    out = {}
    for label in ["定额库ID", "清单库ID", "子目数量", "工作内容", "附注信息", "材料总数"]:
        i = d.find(label)
        if i < 0:
            continue
        m = re.search(r"<td>\s*([^<]+?)\s*<", d[i:i + 300])
        if m:
            out[label] = m.group(1).strip()
    return out

# 台账修正（Chief 核出）：园林绿化那本是 2023 册，不是 2017 册
BOOK_LABEL = {
    "江西省园林绿化工程消耗量定额及统一基价表(2023)": "园林绿化工程(2023 册)",
}

con = sqlite3.connect(os.path.join(OD, "gld.sqlite"))
c = con.cursor()
rows = []

# ---------- vendor=Glodon：定额 ----------
for series, book, n_item in c.execute(
        "SELECT series, book, COUNT(*) FROM norm_item GROUP BY series, book ORDER BY series, book").fetchall():
    htmls = glob.glob(os.path.join(DB_ROOT, "定额库", "*", "定额库", book, "数据", "校验.html"))
    meta = parse_meta(htmls[0]) if htmls else {}
    lid = meta.get("定额库ID", "")
    if lid == "111":
        lid = ""   # 已知坏值（防水2020/文物2017 都读出 111），不可用
    datadir = os.path.dirname(htmls[0]) if htmls else ""
    has_ex = os.path.exists(os.path.join(datadir, "子目数据.datEx"))
    level = "结构+编号/名称/换算明文；数值层不在明文" + ("；另有加密 子目数据.datEx" if has_ex else "")
    rows.append({
        "vendor": "Glodon", "轴": "定额", "序列": series,
        "名称": BOOK_LABEL.get(book, book), "广联达ID": lid, "条数": n_item,
        "人材机": c.execute("SELECT COUNT(*) FROM material WHERE book=?", (book,)).fetchone()[0],
        "工作内容": c.execute("SELECT COUNT(*) FROM text_table WHERE book=? AND tbl='工作内容'", (book,)).fetchone()[0],
        "附注": c.execute("SELECT COUNT(*) FROM text_table WHERE book=? AND tbl='附注信息'", (book,)).fetchone()[0],
        "标准换算": c.execute("SELECT COUNT(*) FROM std_conv WHERE book=?", (book,)).fetchone()[0],
        "可读层级": level,
        "来源文件": os.path.relpath(htmls[0], DB_ROOT) if htmls else "",
    })

# ---------- vendor=Glodon：清单库 / 规则集 ----------
for lib, n in c.execute("SELECT lib, COUNT(*) FROM clause GROUP BY lib ORDER BY lib").fetchall():
    htmls = glob.glob(os.path.join(DB_ROOT, "清单库", lib, "数据", "校验.html"))
    meta = parse_meta(htmls[0]) if htmls else {}
    lid = meta.get("清单库ID", "") or meta.get("定额库ID", "")
    rows.append({"vendor": "Glodon", "轴": "清单库", "序列": "", "名称": lib, "广联达ID": lid,
                 "条数": n, "人材机": "", "工作内容": "", "附注": "", "标准换算": "",
                 "可读层级": "索引明文", "来源文件": os.path.relpath(htmls[0], DB_ROOT) if htmls else ""})
for std, n in c.execute("SELECT standard, COUNT(*) FROM bq_rule GROUP BY standard ORDER BY standard").fetchall():
    src = c.execute("SELECT src_file FROM bq_rule WHERE standard=? LIMIT 1", (std,)).fetchone()[0]
    rows.append({"vendor": "Glodon", "轴": "计算规则", "序列": std, "名称": std, "广联达ID": "",
                 "条数": n, "人材机": "", "工作内容": "", "附注": "", "标准换算": "",
                 "可读层级": "XML 明文 GSP", "来源文件": src})
con.close()

# ---------- vendor=sjms：五库独立一组（只对照，不借价） ----------
if os.path.exists(SJCSV):
    libs = collections.Counter()
    names_bad = collections.Counter()
    for r in csv.DictReader(open(SJCSV, encoding="utf-8-sig", newline="")):
        lib = (r.get("库") or "").strip()
        libs[lib] += 1
        if not re.search(r"[\u4e00-\u9fff]", (r.get("名称") or "")):
            names_bad[lib] += 1
    for lib, n in sorted(libs.items()):
        rows.append({"vendor": "sjms", "轴": "定额", "序列": "sjms " + lib, "名称": lib,
                     "广联达ID": "", "条数": n, "人材机": "", "工作内容": "",
                     "附注": "", "标准换算": "",
                     "可读层级": "明文（.des 已解）；名称异常 %d 条" % names_bad[lib],
                     "来源文件": "sjms-re\\out\\定额库.csv"})
    # sjms 清单（08 清单，待定版）
    rows.append({"vendor": "sjms", "轴": "清单库", "序列": "sjms 08清单(待定版)", "名称": "sjms 清单库",
                 "广联达ID": "", "条数": "见 sjms-re/out/清单库.csv", "人材机": "", "工作内容": "",
                 "附注": "", "标准换算": "", "可读层级": "明文；版本待核实（文件名含 Cazde08/szde08/Atjde08）",
                 "来源文件": "sjms-re\\out\\清单库.csv"})

FIELDS = ["vendor", "轴", "序列", "名称", "广联达ID", "条数", "人材机", "工作内容", "附注", "标准换算", "可读层级", "来源文件"]
op = os.path.join(OD, "三轴家底清单.csv")
with open(op, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
    w.writeheader()
    for r in rows:
        w.writerow(r)

p("写出 %s（%d 行）" % (op, len(rows)))
p("")
p("| vendor | 轴 | 套/册数 | 条数 |")
p("|---|---|---|---|")
agg = collections.defaultdict(lambda: [0, 0])
for r in rows:
    k = (r["vendor"], r["轴"])
    agg[k][0] += 1
    try:
        agg[k][1] += int(r["条数"])
    except Exception:
        pass
for (v, axis), (n, tot) in sorted(agg.items()):
    p("| %s | %s | %d | %s |" % (v, axis, n, tot if tot else "—"))
open(os.path.join(r"D:\dsh\计价软件\_recon", "three_axis_v2.txt"), "w", encoding="utf-8").write("\n".join(L))
