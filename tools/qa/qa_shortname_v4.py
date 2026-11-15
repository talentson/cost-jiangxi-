# -*- coding: utf-8 -*-
"""短名四类独立重算 v4：② 用封闭词表，③ 用「规格尾」判定。只读。"""
import csv, hashlib, os, datetime, io, collections

POOL = r"D:\dsh\计价软件\out\信息价\pool_level_map_v3.csv"
raw = open(POOL, "rb").read()
sha8 = hashlib.sha256(raw).hexdigest()[:8]
mt = datetime.datetime.fromtimestamp(os.path.getmtime(POOL)).strftime("%Y-%m-%d %H:%M:%S")
rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))

UTIL_WORD = {"电","水","天然气","煤气"}
UTIL_NAME_OK = {"自来水","水费","电费","施工用水","生活用水","商业用水","天然气","煤气",
                "民用电","工业用电","柴油","汽油"}  # 整词才认
SPEC_TOKENS = ["综合","中粗","中砂","细砂","粗砂","细","粗","大","小","国产","进口",
               "一级","二级","三级","合格","优等","普通","特级","甲级","乙级",
               "白色","黑色","本色","含税","不含税","地区","价格","参考价","同径"]
STRIP = "0123456789#＃Φφ×xX*.· _/\\()（）[]【】:：,，、'\"“”‘’-"
SIZE = ["mm","cm","kg","t","L","ML","毫升","厘米","毫米","m³","m3"]

def tail_is_spec(tail):
    t = tail
    for ch in STRIP: t = t.replace(ch," ")
    for w in SIZE: t = t.replace(w," ")
    for w in SPEC_TOKENS: t = t.replace(w," ")
    return t.strip()==""

cls = collections.Counter(); ex = {k:collections.Counter() for k in "①②③④"}
l1 = collections.Counter(); short=0; l1_before=0
for r in rows:
    name=(r.get("name") or "").strip(); info=(r.get("info_name") or "").strip()
    level=(r.get("level") or "").strip()
    if level=="1": l1_before+=1
    if not info or len(info)>2:
        continue
    short+=1
    if name==info: k="①"
    elif info in UTIL_WORD and name in UTIL_NAME_OK: k="②"
    elif name.startswith(info) and tail_is_spec(name[len(info):]): k="③"
    else: k="④"
    cls[k]+=1
    ex[k][(name,info,r.get("unit") or "",r.get("price"))]+=1
    if level=="1": l1[k]+=1

print(f"源  pool_level_map_v3.csv  sha8={sha8}  mtime={mt}  rows={len(rows)}")
print(f"info_name≤2 行数 = {short}")
for k in "①②③④": print(f"  {k} = {cls[k]:>5}   (level1 内 {l1[k]:>4})")
print(f"  合计 = {sum(cls.values())}  闭合={sum(cls.values())==short}")
print(f"level1 旧 = {l1_before}   剔除④后 = {l1_before-l1['④']}")
print("\n③ 全部组（判为「同类+规格尾」）")
for (n,i,u,p),c in ex["③"].most_common(60): print(f"  {c:>3}  {n}  ←  {i}  price={p}")
print("\n② 全部组")
for (n,i,u,p),c in ex["②"].most_common(20): print(f"  {c:>3}  {n}  ←  {i}  price={p}")
print("\n④ 争议组：名字里含 info_name 但被我判违规的（前 25）")
n_contains=0
for (n,i,u,p),c in ex["④"].most_common(400):
    if n.startswith(i) or n.endswith(i) or i in n:
        n_contains+=1
        if n_contains<=25: print(f"  {c:>3}  {n}  ←  {i}  price={p}")
print(f"  …④ 中含 info_name 的组共 {n_contains}")
