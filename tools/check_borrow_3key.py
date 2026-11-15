# -*- coding: utf-8 -*-
"""① 三键口径可借基价（权威表）② 902 条「同号异名」归因。"""
import os, re, csv, sqlite3, collections

OD = r"D:\dsh\计价软件\out"
SJ = r"C:\Users\admin\Documents\deepseek-harness\default-workspace\sjms-re\out\定额库.csv"
L = []
def p(*a):
    s = " ".join(str(x) for x in a); L.append(s); print(s)

sj = {}
with open(SJ, "r", encoding="utf-8-sig", newline="") as f:
    for row in csv.DictReader(f):
        code = (row.get("编号") or "").strip()
        if not code:
            continue
        try:
            bp = float(row.get("基价") or 0)
        except Exception:
            bp = 0.0
        sj[code] = {"名称": (row.get("名称") or "").strip(),
                    "单位": (row.get("单位") or "").strip(),
                    "基价": bp, "库": (row.get("库") or "").strip()}

def norm(s):
    s = re.sub(r"[（(][^）)]*[）)]", "", s)
    s = re.sub(r"[\s\u3000·・,，、；;:：\-—－/]+", "", s)
    return re.sub(r"[×*＊]", "x", s).strip()

# sjms 名称「看起来不是名称」的判定
def looks_bad(s):
    if not s:
        return "空"
    if s in ("台班", "10套", "J基价", "m3", "m2", "t", "kg", "套", "个"):
        return "单位/台班"
    if any(k in s for k in ("坡口", "操作过程", "组对", "焊接", "下料", "找正", "找平", "安装、")):
        return "工作内容"
    if re.search(r"[\x00-\x1f]", s) or re.search(r"[A-Za-z0-9\\\^\]\[<>#@]{6,}", s):
        return "乱码/密文"
    cjk = len(re.findall(r"[\u4e00-\u9fff]", s))
    if cjk == 0:
        return "无汉字"
    return ""

con = sqlite3.connect(os.path.join(OD, "gld.sqlite"))
c = con.cursor()
by_book = collections.defaultdict(list)
for book, code, name in c.execute("SELECT book, code, name FROM norm_item"):
    by_book[book].append((code, name))

p("## ① 可借基价（三键口径；单位见注）")
p("")
p("| 分册 | 子目 | 编号重合 | 名称前8字一致 | 归一化全等 | 可借(编号+名称前8+基价>0) | 同号异名 |")
p("|---|---|---|---|---|---|---|")
tot = collections.Counter()
anom = []
for book in sorted(by_book):
    pairs = by_book[book]
    n = len(pairs)
    hit = [(code, name) for code, name in pairs if code in sj]
    pre8 = [(code, name) for code, name in hit if name.strip()[:8] == sj[code]["名称"][:8]]
    nrm = [(code, name) for code, name in hit if norm(name) == norm(sj[code]["名称"])]
    borrow = [(code, name) for code, name in pre8 if sj[code]["基价"] > 0]
    diff = [(code, name) for code, name in hit if name.strip()[:8] != sj[code]["名称"][:8]]
    tot["n"] += n; tot["hit"] += len(hit); tot["pre8"] += len(pre8)
    tot["nrm"] += len(nrm); tot["borrow"] += len(borrow); tot["diff"] += len(diff)
    if n:
        p("| %s | %d | %d | %d | %d | **%d** | %d |" % (book[:22], n, len(hit), len(pre8), len(nrm), len(borrow), len(diff)))
    if len(diff) > 0 and len(pre8) == 0 and len(hit) > 0:
        anom.append((book, len(hit), len(diff)))
p("| **合计** | **%d** | **%d** | **%d** | **%d** | **%d** | **%d** |" % (
    tot["n"], tot["hit"], tot["pre8"], tot["nrm"], tot["borrow"], tot["diff"]))

p("")
p("## ② 「编号撞上但名称 100%% 不一致」的 7 册：%d 条" % sum(a[1] for a in anom))
p("")
p("| 分册 | 同号条数 | sjms 名称类型分布 | sjms 库 |")
p("|---|---|---|---|")
for book, nhit, _ in anom:
    sub = [(code, name) for code, name in by_book[book] if code in sj]
    cats = collections.Counter(looks_bad(sj[code]["名称"]) or "正常名称" for code, _ in sub)
    libs = collections.Counter(sj[code]["库"] for code, _ in sub)
    p("| %s | %d | %s | %s |" % (book[:22], nhit, dict(cats), dict(libs)))

p("")
p("## ③ 抽样（每册 2 条）")
for book, nhit, _ in anom:
    sub = [(code, name) for code, name in by_book[book] if code in sj][:2]
    for code, gname in sub:
        p("  %-10s 广联达=%-26s sjms(库=%s,单位=%s)=%r" % (
            code, gname[:24], sj[code]["库"], sj[code]["单位"], sj[code]["名称"][:34]))

p("")
p("## 注：单位键缺口")
p("- `gld.sqlite.norm_item` **没有单位字段**（单位在 `子目数据.dat` 的 u8+GBK 串里，需与索引记录对齐，尚未做）。")
p("- 因此本轮「三键」实际只能落两键：**编号 + 名称前8字**；单位键标待补。")
p("- sjms 侧有单位列，但广联达侧无对照，无法做单位一致性校验。")

con.close()
open(os.path.join(r"D:\dsh\计价软件\_recon", "borrow_3key.txt"), "w", encoding="utf-8").write("\n".join(L))
p("\nwritten _recon/borrow_3key.txt")
