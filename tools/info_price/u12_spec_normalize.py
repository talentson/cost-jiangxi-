# -*- coding: utf-8 -*-
"""spec_key 归一化（只归一，不拆分）+ 归一前后重复对比。

归一规则（Chief 2026-11-13）：
  ① 全角→半角；② 乘号统一为 `*`（× x X * 之间夹数字才算乘号）；
  ③ 去 `mm` 单位后缀；④ 去空白；⑤ 颜色/产地等括号说明抽到 spec_note，不进 key。
不做的：把 `1000*420*150 1000*300*120` 拆成两行——缺价格单元格列坐标，维持 struct_suspect。

输出两数：因归一而合并（原本 key 不同、归一后同 key）/ 因归一而新发现（归一后才出现的重复组）。
"""
import re
import sqlite3
import sys
import unicodedata
from collections import defaultdict

sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
ISSUE = "2021-06"

NOTE_RE = re.compile(r"[（(]([^）)]*(?:色|产地|品牌|厂家)[^）)]*)[）)]")
MUL_RE = re.compile(r"(?<=\d)\s*[×xX]\s*(?=\d)")


def normalize(spec, name=""):
    """返回 (spec_key, spec_note)。只归一，不拆分。"""
    s = unicodedata.normalize("NFKC", (spec or "").strip())
    notes = NOTE_RE.findall(s)
    s = NOTE_RE.sub("", s)
    s = MUL_RE.sub("*", s)
    s = re.sub(r"(?<=\d)\s*[×xX]\s*(?=\d)", "*", s)
    s = re.sub(r"\s*mm\b", "", s, flags=re.I)
    s = re.sub(r"\s+", "", s)
    s = s.strip("*")
    if not s and name:
        # 空 spec 时用名称里的档位词（如 M32.5、C30、DN100）兜底，仍不算拆分
        m = re.search(r"(M\d+(?:\.\d+)?|C\d{2}|DN\s*\d+|Φ\s*\d+|\d+(?:\.\d+)?\*\d+)", name, re.I)
        s = re.sub(r"\s+", "", m.group(1).lower()) if m else ""
    return s, " | ".join(notes)


con = sqlite3.connect(DB)
con.execute("PRAGMA temp_store=MEMORY")
cur = con.cursor()
cols = [d[1] for d in cur.execute("PRAGMA table_info(info_price)")]
if "spec_note" not in cols:
    cur.execute("ALTER TABLE info_price ADD COLUMN spec_note TEXT")
    print("加列 spec_note")

rows = cur.execute("""select id,name,ifnull(spec,''),ifnull(unit,''),city,price
                      from info_price where issue=? and price>0""", (ISSUE,)).fetchall()

before = defaultdict(set)      # (name, raw spec, unit, city) -> ids
after = defaultdict(set)       # (name, spec_key, unit, city) -> ids
upd = []
for rid, nm, sp, un, city, price in rows:
    key, note = normalize(sp, nm)
    upd.append((key, note, rid))
    before[(nm, (sp or "").strip().lower(), un, city)].add(rid)
    after[(nm, key, un, city)].add(rid)
cur.executemany("update info_price set spec_key=?, spec_note=? where id=?", upd)
con.commit()

def dup_stats(groups):
    dup = {k: v for k, v in groups.items() if len(v) > 1}
    return len(dup), sum(len(v) for v in dup.values()), dup

nb_g, nb_r, dup_before = dup_stats(before)
na_g, na_r, dup_after = dup_stats(after)

# 因归一而合并：归一后同组、而组内成员在归一前分属多个 key
merged_rows = 0
merged_groups = 0
for k, ids in dup_after.items():
    pre = {next(kk for kk in before if rid in before[kk]) for rid in ids}
    if len(pre) > 1:
        merged_groups += 1
        merged_rows += len(ids)
# 因归一而新发现：归一后成组，但归一前这组成员各自独立
new_rows = 0
new_groups = 0
for k, ids in dup_after.items():
    pre_keys = {next(kk for kk in before if rid in before[kk]) for rid in ids}
    if all(len(before[pk]) == 1 for pk in pre_keys) and len(pre_keys) > 1:
        new_groups += 1
        new_rows += len(ids)

print("2021-06 有价行 %d" % len(rows))
print("归一前：重复组 %d / 行 %d" % (nb_g, nb_r))
print("归一后：重复组 %d / 行 %d" % (na_g, na_r))
print("因归一而合并（原不同写法 → 同 key）：组 %d / 行 %d" % (merged_groups, merged_rows))
print("因归一而新发现（原各自唯一、归一后成组）：组 %d / 行 %d" % (new_groups, new_rows))

print("\n合并样例（原来写法不同）：")
shown = 0
for k, ids in dup_after.items():
    pre = {next(kk for kk in before if rid in before[kk]) for rid in ids}
    if len(pre) > 1 and shown < 5:
        raws = sorted({p[1] for p in pre})
        print("   %-18s spec_key=%-16s 原写法 %s" % (k[0][:18], k[1][:16], raws))
        shown += 1

print("\n新发现样例：")
shown = 0
for k, ids in dup_after.items():
    pre_keys = {next(kk for kk in before if rid in before[kk]) for rid in ids}
    if all(len(before[pk]) == 1 for pk in pre_keys) and len(pre_keys) > 1 and shown < 5:
        print("   %-18s key=%-16s 归一前 %d 个独立行" % (k[0][:18], k[1][:16], len(ids)))
        shown += 1

nokey = cur.execute("select count(*) from info_price where issue=? and price>0 and trim(ifnull(spec_key,''))=''",
                    (ISSUE,)).fetchone()[0]
print("\nspec_key 仍为空（无法归一、含合并串/空规格）：%d 行" % nokey)
con.close()
