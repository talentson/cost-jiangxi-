# -*- coding: utf-8 -*-
"""spec_key 归一的「合并 / 新发现」双数原型（只读 info_price，不改库）。
归一规则：乘号统一为 *；去空格；去 mm 后缀；去 (长×宽×厚…) 注记；颜色/产地后缀 ':' 之后移到独立字段。"""
import sqlite3, re, collections

DB = "file:D:/dsh/计价软件/out/信息价/info_price.sqlite?mode=ro"
con = sqlite3.connect(DB, uri=True)

def spec_key(s):
    t = (s or "").strip()
    if not t:
        return "", ""
    # 颜色/产地后缀
    color = ""
    m = re.split(r"[:：]", t, maxsplit=1)
    if len(m) == 2:
        t, color = m[0], m[1].strip()
    # 去注记括注（含"长×宽×厚"）
    t = re.sub(r"[（(][^）)]*[）)]", "", t)
    # 乘号统一
    t = re.sub(r"[×xX*＊]", "*", t)
    t = re.sub(r"\s+", "", t)
    # 去 mm 后缀
    t = re.sub(r"mm$", "", t, flags=re.I)
    return t, color

rows = []
for iid, nm, sp, un, ct, pr, iss in con.execute(
        "select id,name,ifnull(spec,''),unit_norm,city,price,issue from info_price "
        "where issue='2021-06' and usable=1 and price is not null"):
    key, color = spec_key(sp)
    rows.append((iid, nm, sp, key, color, un, ct, float(pr)))

def dup(groups):
    g = collections.defaultdict(list)
    for r in groups:
        g[(r[1], r[3], r[5], r[6], r[4])].append(r)   # name, spec_key, unit, city, color
    return {k: v for k, v in g.items() if len(v) > 1}

before = collections.defaultdict(list)
for r in rows:
    before[(r[1], r[2].strip(), r[5], r[6])].append(r)   # 用原始 spec
b_dup = {k: v for k, v in before.items() if len(v) > 1}

g = collections.defaultdict(list)
for r in rows:
    g[(r[1], r[3], r[5], r[6], r[4])].append(r)
a_dup = {k: v for k, v in g.items() if len(v) > 1}

print("2021-06 有价行 =", len(rows), "（全口径：含全省/县区）")
print(f"归一前 同键多价组 = {len(b_dup)}  行 = {sum(len(v) for v in b_dup.values())}")
print(f"归一后 同键多价组 = {len(a_dup)}  行 = {sum(len(v) for v in a_dup.values())}")

merged_rows, merged_groups = 0, 0
new_rows, new_groups = 0, 0
for k, v in a_dup.items():
    raws = {r[2].strip() for r in v}
    prices = {round(r[7], 2) for r in v}
    was_dup = any((k[0], raw, k[2], k[3]) in b_dup for raw in raws)
    if len(raws) > 1 and was_dup:
        merged_groups += 1; merged_rows += len(v)
    if not was_dup:
        new_groups += 1; new_rows += len(v)
print(f"\n因归一而「合并」的组 = {merged_groups}  行 = {merged_rows}（原来写法不同、归一后同键）")
print(f"因归一而「新发现」同键多价 = {new_groups} 组  行 = {new_rows}")
print("\n合并样例（归一后才同键，且价不同）：")
n = 0
for k, v in a_dup.items():
    raws = {r[2].strip() for r in v}
    prices = {round(r[7], 2) for r in v}
    if len(raws) > 1 and len(prices) > 1 and n < 8:
        n += 1
        print(f"  {k[0][:14]} | 归一='{k[1]}' | {k[3]} | 原始 {sorted(raws)[:3]}")
        print(f"      价 {sorted(prices)}")
print("\n仅写法不同、价相同（归一后可直接合并、不构成多价）：")
same = 0
for k, v in a_dup.items():
    raws = {r[2].strip() for r in v}
    prices = {round(r[7], 2) for r in v}
    if len(raws) > 1 and len(prices) == 1:
        same += len(v)
print(f"  行 = {same}")
