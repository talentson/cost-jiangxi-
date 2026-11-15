# -*- coding: utf-8 -*-
"""短名四类终版重算：② 封闭词表；③ 规格尾（含范围符/以内以外/φ）。行级 + 键级双计。"""
import csv, hashlib, os, datetime, io, collections, json
POOL=r"D:\dsh\计价软件\out\信息价\pool_level_map_v3.csv"
raw=open(POOL,"rb").read(); sha8=hashlib.sha256(raw).hexdigest()[:8]
mt=datetime.datetime.fromtimestamp(os.path.getmtime(POOL)).strftime("%Y-%m-%d %H:%M:%S")
rows=list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
UTIL={"电","水","天然气","煤气"}; UTIL_OK={"自来水","水费","电费","施工用水","生活用水","商业用水","天然气","煤气","民用电","工业用电","柴油","汽油"}
SPEC=["综合","中粗","中砂","细砂","粗砂","细","粗","大","小","国产","进口","一级","二级","三级","合格","优等","普通","特级","甲级","乙级","白色","黑色","本色","含税","不含税","地区","价格","参考价","同径","以内","以外","以上","以下","至","号"]
STRIP="0123456789#＃Φφ×xX*.·~～-_/\\()（）[]【】:：,，、'\"“”‘’ "
SIZE=["mm","cm","kg","t","L","ML","毫升","厘米","毫米","m³","m3","目"]
def spec_tail(t):
    for ch in STRIP: t=t.replace(ch," ")
    for w in SIZE: t=t.replace(w," ")
    for w in SPEC: t=t.replace(w," ")
    return t.strip()==""
def classify(n,i):
    if n==i: return "①"
    if i in UTIL and n in UTIL_OK: return "②"
    if n.startswith(i) and spec_tail(n[len(i):]): return "③"
    return "④"
rowc=collections.Counter(); keyc=collections.Counter(); l1=collections.Counter()
keys=collections.defaultdict(set); ex=collections.defaultdict(collections.Counter)
l1_before=0; short=0
for r in rows:
    n=(r.get("name") or "").strip(); i=(r.get("info_name") or "").strip()
    if (r.get("level") or "")=="1": l1_before+=1
    if not i or len(i)>2: continue
    short+=1
    k=classify(n,i)
    rowc[k]+=1; keys[k].add((r.get("member_code"),n,i)); ex[k][(n,i,r.get("unit") or "",r.get("price"))]+=1
    if (r.get("level") or "")=="1": l1[k]+=1
print(f"源 sha8={sha8} mtime={mt} rows={len(rows)}")
print(f"info_name≤2 行={short}")
print(f"{'类':<3}{'行数':>7}{'唯一键':>8}{'level1行':>9}")
for k in "①②③④": print(f"{k:<3}{rowc[k]:>7}{len(keys[k]):>8}{l1[k]:>9}")
print(f"合计 行={sum(rowc.values())} 键={sum(len(v) for v in keys.values())} 闭合={sum(rowc.values())==short}")
print(f"level1 旧={l1_before} 剔除④后={l1_before-l1['④']}")
print(f"\n③ 组数（唯一键）={len(keys['③'])}  行={rowc['③']}")
print("③ 最频繁 20：")
for (n,i,u,p),c in ex["③"].most_common(20): print(f"   {c:>3}  {n}  ←  {i}")
# 22 行漏洞清单逐条对照
leak=r"D:\dsh\计价软件\out\信息价\_gate\短名判据漏洞_22行_20261113.csv"
if os.path.exists(leak):
    L=list(csv.DictReader(io.StringIO(open(leak,"rb").read().decode("utf-8-sig"))))
    print(f"\nChief 22 行清单 {len(L)} 行，按本终版判据逐条判：")
    bad=0
    for r in L:
        k=classify((r.get("name") or "").strip(),(r.get("info_name") or "").strip())
        flag="OK" if k=="④" else "!! 判成"+k
        if k!="④": bad+=1
        print(f"   {r.get('member_code'):<9} {r.get('name'):<12}←{(r.get('info_name') or ''):<4} {r.get('unit'):<4} {r.get('price'):>8}  →{k}  {flag}")
    print(f"   判非④的 {bad} 行")
