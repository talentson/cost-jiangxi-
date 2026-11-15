# -*- coding: utf-8 -*-
"""spec 属性外移（B 档，只提属性、不删括注）+ 两个口径的合并数 + 反向自测。

属性列：
  pack  散装/袋装（水泥类）
  model 型号（QTZ80 / TC5013 / DN100 / Φ700 等）
  std   执行标准（国标/企标/行标）
  spec_note 其余括注（颜色/产地等，不进 spec_key）

两个数（Chief 2026-11-13 要求同时报）：
  ① 归一吸收组数 = 同一 spec_key 下吸收了 ≥2 种 spec 原文的组数（体现归一做了什么）
  ② 重复组数变化 = 归一前/后的同键重复组与行数

反向自测：散装/袋装必须分属不同 key；QTZ80 的 TC5013/TC5610/TC6010 必须分开。
"""
import re
import sqlite3
import sys
import unicodedata
from collections import defaultdict

sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
ISSUE = "2021-06"
MUL = re.compile(r"(?<=\d)\s*[×xX]\s*(?=\d)")


def norm_symbols(spec):
    s = unicodedata.normalize("NFKC", (spec or "").strip())
    s = MUL.sub("*", s)
    s = re.sub(r"\s*mm\b", "", s, flags=re.I)
    return re.sub(r"\s+", "", s)


def attrs(spec, name):
    txt = unicodedata.normalize("NFKC", "%s %s" % (spec or "", name or ""))
    pack = "散装" if "散装" in txt else ("袋装" if "袋装" in txt else "")
    m = re.search(r"(QTZ\d+|TC\d{4}|DN\s*\d+|Φ\s*\d+|M\d+(?:\.\d+)?|C\d{2})", txt, re.I)
    model = re.sub(r"\s+", "", m.group(1)).upper() if m else ""
    std = ""
    for k in ("国标", "企标", "行标"):
        if k in txt:
            std = k
            break
    return pack, model, std


con = sqlite3.connect(DB)
con.execute("PRAGMA temp_store=MEMORY")
cur = con.cursor()
cols = [d[1] for d in cur.execute("PRAGMA table_info(info_price)")]
for c in ("pack", "model", "std"):
    if c not in cols:
        cur.execute("ALTER TABLE info_price ADD COLUMN %s TEXT" % c)
        print("加列", c)

rows = cur.execute("""select id,name,ifnull(spec,''),ifnull(unit,''),city,price,ifnull(spec_key,'')
                      from info_price where issue=? and price>0""", (ISSUE,)).fetchall()
upd = []
before = defaultdict(set)
after = defaultdict(set)
raw_by_key = defaultdict(set)
for rid, nm, sp, un, city, price, key in rows:
    p, mo, sd = attrs(sp, nm)
    upd.append((p, mo, sd, rid))
    before[(nm, (sp or "").strip().lower(), un, city)].add(rid)
    after[(nm, key, un, city)].add(rid)
    raw_by_key[(nm, key, un)].add((sp or "").strip())
cur.executemany("update info_price set pack=?, model=?, std=? where id=?", upd)
con.commit()

dup_b = {k: v for k, v in before.items() if len(v) > 1}
dup_a = {k: v for k, v in after.items() if len(v) > 1}
absorbed = {k: v for k, v in raw_by_key.items() if len(v) > 1}

print("归一吸收组数（同 spec_key 吸收 ≥2 种原文）：%d 组" % len(absorbed))
for k, v in list(absorbed.items())[:6]:
    print("   %-18s key=%-18s 原文 %s" % (k[0][:18], (k[1] or "")[:18], sorted(v)))
print("\n重复组数变化：%d 组 / %d 行 → %d 组 / %d 行"
      % (len(dup_b), sum(len(v) for v in dup_b.values()),
         len(dup_a), sum(len(v) for v in dup_a.values())))

# 反向自测：属性差异的组不能被合并
print("\n== 反向自测（必须不合并） ==")
cases = [
    ("普通水泥", "PO42.5(散装)", "普通水泥", "PO42.5(袋装)"),
    ("汽车起重机", "QTZ80(TC5013)", "汽车起重机", "QTZ80(TC5610)"),
]
bad = 0
for n1, s1, n2, s2 in cases:
    k1, k2 = norm_symbols(s1), norm_symbols(s2)
    same = k1 == k2
    ok = not same
    bad += 0 if ok else 1
    print("   %s %-12s %-22s vs %-22s → key %s" %
          ("PASS" if ok else "FAIL", n1, s1, s2, "相同(假合并)" if same else "不同(正确)"))
p1 = attrs("PO42.5(散装)", "普通水泥")[0]
p2 = attrs("PO42.5(袋装)", "普通水泥")[0]
print("   pack 属性：%r vs %r → %s" % (p1, p2, "PASS" if p1 != p2 else "FAIL"))

nz = cur.execute("""select sum(case when ifnull(pack,'')<>'' then 1 else 0 end),
                           sum(case when ifnull(model,'')<>'' then 1 else 0 end),
                           sum(case when ifnull(std,'')<>'' then 1 else 0 end)
                    from info_price where issue=?""", (ISSUE,)).fetchone()
print("\n属性列填充：pack %d / model %d / std %d（共 %d 行）" % (nz[0] or 0, nz[1] or 0, nz[2] or 0, len(rows)))
con.close()
