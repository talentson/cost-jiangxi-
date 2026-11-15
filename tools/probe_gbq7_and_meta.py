# -*- coding: utf-8 -*-
"""A) GBQ7 解压流逐 token 标注；B) 2017 全 11 册 与 校验.html 元数据全库校验。"""
import os, re, struct, glob, csv, sqlite3, collections

OUT = r"D:\dsh\计价软件\_recon"
OUTD = os.path.join(OUT, "gbq7_decomp")
DB = r"D:\Program Files\Glodon\数据库30.0\江西\定额库"
L = []
def p(*a):
    s = " ".join(str(x) for x in a); L.append(s); print(s)

# ---------------- A ----------------
p("########## A. GBQ7 解压流 token 标注（FuncData / Bid）")
def annotate(b, limit=90):
    i, out = 0, []
    while i < len(b) and len(out) < limit:
        # UTF-16 串
        m = re.match(rb"(?:[\x20-\x7e]\x00|[\x00-\xff][\x4e-\x9f]){2,}", b[i:])
        if m and len(m.group()) >= 4:
            try:
                s = m.group().decode("utf-16-le")
                if all(ord(c) >= 32 for c in s):
                    out.append((i, "utf16(%d)" % len(m.group()), s[:40]))
                    i += len(m.group()); continue
            except Exception:
                pass
        # ASCII 标签
        m = re.match(rb"[_A-Za-z]{3,}", b[i:])
        if m:
            out.append((i, "ascii", m.group().decode("ascii")))
            i += len(m.group()); continue
        # double
        if i + 8 <= len(b):
            v = struct.unpack_from("<d", b, i)[0]
            if v == v and 1e-6 <= abs(v) <= 1e7 and len(repr(v)) <= 12:
                out.append((i, "f64", v)); i += 8; continue
        # int32
        if i + 4 <= len(b):
            v = struct.unpack_from("<i", b, i)[0]
            out.append((i, "i32", v)); i += 4; continue
        out.append((i, "byte", "%02x" % b[i])); i += 1
    return out

for nm in ["GSPFiles_FuncData", "GSPFiles_Bid"]:
    fp = os.path.join(OUTD, nm + ".bin")
    if not os.path.exists(fp):
        continue
    b = open(fp, "rb").read()
    p("")
    p("=== %s.bin  %d 字节" % (nm, len(b)))
    for off, kind, v in annotate(b, 70):
        p("   0x%05x  %-12s %r" % (off, kind, v))

# ---------------- B ----------------
p("")
p("########## B. 2017 全 11 册：明文抽取条数 vs 校验.html 元数据")
def parse_meta(html_path):
    d = open(html_path, "rb").read().decode("gbk", "replace")
    def grab(label):
        i = d.find(label)
        if i < 0:
            return None
        seg = d[i:i + 300]
        m = re.search(r"<td>\s*(?:<em>)?\s*([^<]+?)\s*<", seg)
        return m.group(1).strip() if m else None
    meta = {}
    meta["库ID"] = grab("定额库ID")
    meta["子目数量"] = grab("子目数量")
    meta["工作内容"] = grab("工作内容")
    meta["附注信息"] = grab("附注信息")
    meta["材料总数"] = grab("材料总数")
    meta["系数换算"] = grab("系数换算")
    meta["每增减换算"] = grab("每增减换算")
    meta["定额库名称"] = grab("定额库名称")
    return meta

con = sqlite3.connect(r"D:\dsh\计价软件\out\gld.sqlite")
c = con.cursor()
books = [r[0] for r in c.execute("SELECT DISTINCT book FROM norm_item").fetchall()]
p("| 分册 | 元数据子目 | 实测子目 | 吻合 | 元数据工作内容 | 实测 | 吻合 | 元数据材料 | 实测 | 吻合 |")
p("|---|---|---|---|---|---|---|---|---|---|")
tot = collections.Counter()
for book in sorted(books):
    # 找到该分册的 校验.html
    cand = glob.glob(os.path.join(DB, "*", "定额库", book, "数据", "校验.html")) + \
           glob.glob(os.path.join(DB, book, "数据", "校验.html"))
    if not cand:
        continue
    meta = parse_meta(cand[0])
    n_item = c.execute("SELECT COUNT(*) FROM norm_item WHERE book=?", (book,)).fetchone()[0]
    n_wc = c.execute("SELECT COUNT(*) FROM text_table WHERE book=? AND tbl='工作内容'", (book,)).fetchone()[0]
    n_note = c.execute("SELECT COUNT(*) FROM text_table WHERE book=? AND tbl='附注信息'", (book,)).fetchone()[0]
    n_mat = c.execute("SELECT COUNT(*) FROM material WHERE book=?", (book,)).fetchone()[0]
    mi = meta.get("子目数量")
    mw = meta.get("工作内容")
    mm = meta.get("材料总数", "")
    mm = mm.split("/")[0] if mm else None
    ok_i = (mi == str(n_item))
    ok_w = (mw == str(n_wc))
    ok_m = (mm == str(n_mat))
    tot["item_ok"] += ok_i; tot["item"] += 1
    tot["wc_ok"] += ok_w
    tot["mat_ok"] += ok_m
    p("| %s | %s | %d | %s | %s | %d | %s | %s | %d | %s |" % (
        book[:26], mi, n_item, "✅" if ok_i else "差 %s" % ((int(mi) - n_item) if mi and mi.isdigit() else "?"),
        mw, n_wc, "✅" if ok_w else "✗",
        mm, n_mat, "✅" if ok_m else ("差 %s" % ((int(mm) - n_mat) if mm and mm.isdigit() else "?")))) 
p("")
p("小计：子目数量吻合 %d/%d，工作内容吻合 %d/%d，材料数量吻合 %d/%d" % (
    tot["item_ok"], tot["item"], tot["wc_ok"], tot["item"], tot["mat_ok"], tot["item"]))

open(os.path.join(OUT, "gbq7_and_meta.txt"), "w", encoding="utf-8").write("\n".join(L))
p("\nwritten gbq7_and_meta.txt")
