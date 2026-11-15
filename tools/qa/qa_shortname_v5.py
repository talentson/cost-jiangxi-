# -*- coding: utf-8 -*-
"""短名四类 v5 终版：③ 追加「字母等级码」（P.O / HPB300 / C01-1 / 32.5R）。
行级 + 键级双计，并与数据侧 v2 清单逐行对齐。"""
import csv, hashlib, os, datetime, io, collections, re, json
POOL=r"D:\dsh\计价软件\out\信息价\pool_level_map_v3.csv"
V2=r"D:\dsh\计价软件\out\信息价\_gate\短名假匹配_清单_v2.csv"
raw=open(POOL,"rb").read(); sha8=hashlib.sha256(raw).hexdigest()[:8]
mt=datetime.datetime.fromtimestamp(os.path.getmtime(POOL)).strftime("%Y-%m-%d %H:%M:%S")
rows=list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
UTIL={"电","水","天然气","煤气"}
OK={"自来水","水费","电费","施工用水","生活用水","商业用水","天然气","煤气","民用电","工业用电","柴油","汽油","污水"}
SPEC=["综合","中粗","中砂","细砂","粗砂","细","粗","大","小","国产","进口","一级","二级","三级",
      "合格","优等","普通","特级","甲级","乙级","白色","黑色","本色","含税","不含税","地区",
      "价格","参考价","同径","以内","以外","以上","以下","至","号"]
STRIP="0123456789#＃Φφ×xX*.·~～-_/\\()（）[]【】:：,，、'\"“”‘’ "
SIZE=["mm","cm","kg","t","L","ML","毫升","厘米","毫米","m³","m3","目"]
LATIN=re.compile(r"^[A-Za-z0-9.\-]+$")

def tail_is_spec(tail):
    t=tail
    for ch in STRIP: t=t.replace(ch," ")
    for w in SIZE: t=t.replace(w," ")
    for w in SPEC: t=t.replace(w," ")
    # 剩下的 token：字母等级码（P.O / HPB300 / C01-1 / R）算规格
    rest=[x for x in t.split() if x]
    return all(LATIN.match(x) for x in rest)

def classify(n,i):
    if n==i: return "①"
    if i in UTIL and n in OK: return "②"
    if n.startswith(i) and tail_is_spec(n[len(i):]): return "③"
    return "④"

rowc=collections.Counter(); keyc=collections.defaultdict(set); l1=collections.Counter()
ex=collections.defaultdict(collections.Counter); short=0; l1_before=0
mine4=collections.Counter()
for r in rows:
    n=(r.get("name") or "").strip(); i=(r.get("info_name") or "").strip()
    if (r.get("level") or "")=="1": l1_before+=1
    if not i or len(i)>2: continue
    short+=1
    k=classify(n,i)
    rowc[k]+=1; keyc[k].add((r.get("member_code"),n,i)); ex[k][(n,i)]+=1
    if (r.get("level") or "")=="1": l1[k]+=1
    if k=="④": mine4[(r.get("member_code"),n,i)]+=1

print(f"源 sha8={sha8} mtime={mt} rows={len(rows)}")
print(f"info_name≤2 行={short}")
print(f"{'类':<3}{'行数':>7}{'唯一键':>8}{'level1行':>9}")
for k in "①②③④": print(f"{k:<3}{rowc[k]:>7}{len(keyc[k]):>8}{l1[k]:>9}")
print(f"合计 行={sum(rowc.values())} 闭合={sum(rowc.values())==short}")
print(f"level1 旧={l1_before} 剔除④后={l1_before-rowc['④']}")

theirs=collections.Counter()
for r in csv.DictReader(io.StringIO(open(V2,"rb").read().decode("utf-8-sig"))):
    theirs[((r.get("member_code") or "").strip(),(r.get("name") or "").strip(),(r.get("info_name") or "").strip())]+=1
print(f"\n数据侧 v2 清单行数={sum(theirs.values())}")
om=mine4-theirs; ot=theirs-mine4
print(f"仅我④={sum(om.values())} 仅他④={sum(ot.values())}")
for k,c in om.most_common(10): print("  仅我:",c,k)
for k,c in ot.most_common(10): print("  仅他:",c,k)
print("\n③ 唯一组 =",len(ex["③"]))
