# -*- coding: utf-8 -*-
"""2017 序列各分册校验（按 Chief 口径）：
   每册条数 + 与 校验.html 全项对齐 + 与 sjms 同编号重合率/名称一致率/可补价覆盖率。
口径声明：不报「基价通过率」——2017 明文层没有基价数值。
"""
import os, re, csv, sqlite3, glob, collections

DB = r"D:\Program Files\Glodon\数据库30.0\江西\定额库"
OD = r"D:\dsh\计价软件\out"
SJ = r"C:\Users\admin\Documents\deepseek-harness\default-workspace\sjms-re\out\定额库.csv"
L = []
def p(*a):
    s = " ".join(str(x) for x in a); L.append(s); print(s)

# ---------- 校验.html 通用解析 ----------
def parse_meta(path):
    d = open(path, "rb").read().decode("gbk", "replace")
    d = d.replace("<em>", "").replace("</em>", "")
    meta = collections.OrderedDict()
    for m in re.finditer(r"<th[^>]*>([^<]{2,20})</th>\s*<td[^>]*>([^<]{0,200})</td>", d):
        k = m.group(1).strip()
        v = m.group(2).strip()
        if k and k not in meta:
            meta[k] = v
    return meta

def find_html(book):
    c = glob.glob(os.path.join(DB, "*", "定额库", book, "数据", "校验.html"))
    c += glob.glob(os.path.join(DB, book, "数据", "校验.html"))
    return c[0] if c else None

# ---------- sjms ----------
sj_base = {}
sj_all = {}
if os.path.exists(SJ):
    with open(SJ, "r", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            code = (row.get("编号") or "").strip()
            if not code:
                continue
            sj_all[code] = row
            try:
                bp = float(row.get("基价") or 0)
            except Exception:
                bp = 0.0
            if bp > 0:
                sj_base[code] = (bp, (row.get("名称") or "").strip())

con = sqlite3.connect(os.path.join(OD, "gld.sqlite"))
c = con.cursor()
# 一次性读入内存，避免逐条 SQL（norm_item 无索引，逐条查会退化成 8.6 万行全表扫）
by_book = collections.defaultdict(list)   # book -> [(code, name)]
for book, code, name in c.execute("SELECT book, code, name FROM norm_item"):
    by_book[book].append((code, name))
cnt = {r[0]: r[1] for r in c.execute("SELECT book, COUNT(*) FROM norm_item GROUP BY book")}
cnt_mat = {r[0]: r[1] for r in c.execute("SELECT book, COUNT(*) FROM material GROUP BY book")}
cnt_txt = {(r[0], r[1]): r[2] for r in c.execute(
    "SELECT book, tbl, COUNT(*) FROM text_table GROUP BY book, tbl")}
cnt_conv = {r[0]: r[1] for r in c.execute("SELECT book, COUNT(*) FROM std_conv GROUP BY book")}
books = sorted(by_book.keys())

rows = []
for book in books:
    h = find_html(book)
    meta = parse_meta(h) if h else {}
    n_item = cnt.get(book, 0)
    n_mat = cnt_mat.get(book, 0)
    n_wc = cnt_txt.get((book, "工作内容"), 0)
    n_note = cnt_txt.get((book, "附注信息"), 0)
    n_conv = cnt_conv.get(book, 0)

    # 全项对齐
    checks = []
    def cmp(label, mine, key=None):
        v = meta.get(key or label)
        if v is None:
            return
        v = v.split("/")[0].strip()
        try:
            vi = int(v)
        except Exception:
            return
        checks.append((label, vi, mine))

    cmp("子目数量", n_item)
    cmp("工作内容", n_wc)
    cmp("附注信息", n_note)
    cmp("材料总数", n_mat)
    n_all = len(checks)
    n_ok = len([x for x in checks if x[1] == x[2]])

    # sjms 重合（内存比对）
    pairs = by_book[book]
    hit = [(code, name) for code, name in pairs if code in sj_all]
    hit_base = [(code, name) for code, name in hit if code in sj_base]
    name_ok = 0
    for code, name in hit:
        s = sj_all[code].get("名称") or ""
        if name.strip()[:8] == s.strip()[:8]:
            name_ok += 1
    rows.append({
        "分册": book, "元数据": meta,
        "子目": n_item, "材料": n_mat, "工作内容": n_wc, "附注": n_note, "标准换算": n_conv,
        "对齐项": n_all, "对齐达成": n_ok,
        "sjms重合": len(hit), "sjms可补价": len(hit_base),
        "重合率": (100.0 * len(hit) / n_item) if n_item else 0,
        "可补价率": (100.0 * len(hit_base) / n_item) if n_item else 0,
        "名称一致": name_ok,
        "名称一致率": (100.0 * name_ok / len(hit)) if hit else 0,
    })

# ---------- 输出 ----------
p("## 2017 序列各分册校验（口径：条数 + 校验.html 全项对齐 + sjms 同编号重合率）")
p("")
p("| 分册 | 子目 | 材料 | 工作内容 | 附注 | 标准换算 | 对齐 校验.html | sjms 同编号 | 重合率 | 其中可补基价 | 可补价率 | 名称一致率 |")
p("|---|---|---|---|---|---|---|---|---|---|---|---|")
for r in rows:
    p("| %s | %d | %d | %d | %d | %d | %d/%d | %d | %.1f%% | %d | %.1f%% | %.1f%% |" % (
        r["分册"][:24], r["子目"], r["材料"], r["工作内容"], r["附注"], r["标准换算"],
        r["对齐达成"], r["对齐项"], r["sjms重合"], r["重合率"], r["sjms可补价"], r["可补价率"],
        r["名称一致率"]))

p("")
p("## 对齐明细（仅列未达成项）")
for r in rows:
    for k, v in r["元数据"].items():
        pass
p("（逐册差异见 CSV）")

# CSV
op = os.path.join(OD, "2017各册校验.csv")
with open(op, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f)
    w.writerow(["分册", "子目", "材料", "工作内容", "附注", "标准换算",
                "校验html_子目", "校验html_工作内容", "校验html_附注", "校验html_材料",
                "对齐达成项", "sjms同编号", "重合率%", "可补基价", "可补价率%", "名称一致数", "名称一致率%"])
    for r in rows:
        m = r["元数据"]
        w.writerow([r["分册"], r["子目"], r["材料"], r["工作内容"], r["附注"], r["标准换算"],
                    m.get("子目数量", ""), m.get("工作内容", ""), m.get("附注信息", ""),
                    (m.get("材料总数", "") or "").split("/")[0],
                    "%d/%d" % (r["对齐达成"], r["对齐项"]),
                    r["sjms重合"], "%.2f" % r["重合率"], r["sjms可补价"], "%.2f" % r["可补价率"],
                    r["名称一致"], "%.2f" % r["名称一致率"]])
p("")
p("写出 %s（%d 册）" % (op, len(rows)))

# 汇总
tot_item = sum(r["子目"] for r in rows)
tot_hit = sum(r["sjms重合"] for r in rows)
p("")
p("## 汇总")
p("- 分册数 %d，明文子目合计 %d" % (len(rows), tot_item))
p("- sjms 同编号重合合计 %d（%.1f%%）" % (tot_hit, 100.0 * tot_hit / tot_item if tot_item else 0))
p("- 对齐达成 %d/%d 项" % (sum(r["对齐达成"] for r in rows), sum(r["对齐项"] for r in rows)))
p("- **口径声明**：本表不含「基价通过率」。2017 明文层 0 个 double，基价不存于明文；")
p("  2004 序列的「可补基价」= 能借 sjms 已解基价补上的条数，是**补价覆盖率**不是正确率。")

open(os.path.join(OD, "2017各册校验.md"), "w", encoding="utf-8").write("\n".join(L))
p("\nwritten 2017各册校验.md / .csv")
