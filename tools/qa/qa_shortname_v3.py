# -*- coding: utf-8 -*-
"""短名四类独立重算（③用「剩余部分是规格/噪声而非商品名词」判）。
只读 pool_level_map_v3.csv。"""
import csv, re, hashlib, json, datetime, io, collections

POOL = r"D:\dsh\计价软件\out\信息价\pool_level_map_v3.csv"
raw = open(POOL, "rb").read()
sha8 = hashlib.sha256(raw).hexdigest()[:8]
mt = datetime.datetime.fromtimestamp(__import__("os").path.getmtime(POOL)).strftime("%Y-%m-%d %H:%M:%S")
rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
print("pool sha8=%s mtime=%s rows=%d" % (sha8, mt, len(rows)))

UTIL = {"电", "水", "天然气", "煤气"}
# 允许出现在「规格尾」里的封闭词表：量词/等级/规格性中文
SPEC_TOKENS = ["综合", "中粗", "中砂", "细", "粗", "大", "小", "国产", "进口",
               "一级", "二级", "三级", "合格", "优等", "普通", "特级", "甲级", "乙级",
               "白色", "黑色", "本色", "含税", "不含税", "地区", "价格", "参考价"]
STRIP_CHARS = "0123456789#＃Φφ×xX*. -_/\\()（）[]【】:：,，、'\"“”‘’"
SIZE_WORDS = ["mm", "cm", "m", "kg", "t", "L", "ML", "毫升", "厘米", "毫米"]

def tail_is_spec(tail):
    """tail 全是数字/规格符/封闭规格词 → 是规格尾"""
    t = tail
    for ch in STRIP_CHARS:
        t = t.replace(ch, " ")
    for w in SIZE_WORDS:
        t = t.replace(w, " ")
    for w in SPEC_TOKENS:
        t = t.replace(w, " ")
    return t.strip() == ""

allst = collections.Counter()
cls = {"①": 0, "②": 0, "③": 0, "④": 0}
ex = {k: collections.Counter() for k in cls}
lvl1_before = lvl1_after = 0
short_rows = 0
tot = 0
for r in rows:
    name = (r.get("name") or "").strip()
    info = (r.get("info_name") or "").strip()
    unit = (r.get("unit") or "").strip()
    iu = (r.get("info_unit") or "").strip() if "info_unit" in r else ""
    level = (r.get("level") or "").strip()
    is_l1 = (level == "1")
    if is_l1:
        lvl1_before += 1
    if not info or len(info) > 2:
        if is_l1:
            lvl1_after += 1
        continue
    short_rows += 1
    if name == info:
        k = "①"
    elif info in UTIL and name.endswith(info):
        k = "②"
    elif name.startswith(info) and tail_is_spec(name[len(info):]):
        k = "③"
    else:
        k = "④"
    cls[k] += 1
    ex[k][(name, info, unit, r.get("price"))] += 1
    if is_l1 and k == "④":
        lvl1_after -= 0  # 剔除：不计
    # 上面逻辑：level1_after 只在非④时累加 → 见下修正

# 重新按四类算 level1
cls_l1 = collections.Counter()
for r in rows:
    name = (r.get("name") or "").strip(); info = (r.get("info_name") or "").strip()
    if (r.get("level") or "") != "1": continue
    if not info or len(info) > 2: continue
    if name == info: k="①"
    elif info in UTIL and name.endswith(info): k="②"
    elif name.startswith(info) and tail_is_spec(name[len(info):]): k="③"
    else: k="④"
    cls_l1[k]+=1

DEN = sum(1 for r in rows if (r.get("level") or "").strip() in ("0","1"))  # 分母口径稍后核
print("\ninfo_name≤2 行数 =", short_rows)
for k in ["①","②","③","④"]:
    print(f"  {k} = {cls[k]:>5}   level1 内 {cls_l1[k]:>4}")
print("  合计 =", sum(cls.values()), " 闭合:", sum(cls.values()) == short_rows)
print("\nlevel1 命中(旧) =", lvl1_before)
print("剔除④后 level1 =", lvl1_before - cls_l1["④"])
print("\n--- ③ 明细（谁被判成「带规格」）---")
for (n,i,u,p),c in ex["③"].most_common(20):
    print(f"  {c:>3}  {n}  ←  {i}   unit={u} price={p}")
print("\n--- ④ 前 20 组 ---")
for (n,i,u,p),c in ex["④"].most_common(20):
    print(f"  {c:>3}  {n}  ←  {i}   unit={u} price={p}")
print("\n--- ② 全部 ---")
for (n,i,u,p),c in ex["②"].most_common(10):
    print(f"  {c:>3}  {n}  ←  {i}   unit={u} price={p}")
