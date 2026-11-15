# -*- coding: utf-8 -*-
"""跨系统分叉三列（Chief 2026-11-14）：CITY+PROV 合并后按「表-05 若能接 thesaurus 是否可救」拆
   ① 别名缺失：表-05 名 与 覆盖率命中名 属同一 thesaurus 族（同族可打通），表-05 未接别名 -> 能力缺口
   ② 省价兜底待核：跨族、但库内有同名省价行或吸水砖/石屑这类口径性问题 -> 待引擎核
   ③ 其余：跨族、覆盖率靠子串/档位宽松命中 -> 覆盖率过宽，应剔
"""
import csv, os, sys, json, sqlite3
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")
B=r"D:\dsh\计价软件"
DEC=os.path.join(B,r"out\信息价\_gate\覆盖率v3_逐行分解.csv")
T05=os.path.join(B,r"out\reports\表05_全量.json")
DB=os.path.join(B,r"out\信息价\info_price.sqlite")
sys.path.insert(0, os.path.join(B,"tools","info_price")); sys.path.insert(0, os.path.join(B,"tools","engine"))
import thesaurus as T
import info_price as M
print("thesaurus 族数：%d"%len(T.FAMILIES) if hasattr(T,"FAMILIES") else "thesaurus 载入")
con=sqlite3.connect("file:"+DB.replace("\\","/")+"?mode=ro",uri=True)
prov_names=set()
for (nm,) in con.execute("""select distinct name from info_price where issue='2021-06'
        and ifnull(usable,1)=1 and price>0 and ifnull(price_scope,'') like 'PROVINCE%'"""):
    prov_names.add(M.norm(nm))
books=json.load(open(T05,encoding="utf-8"))
st=defaultdict(set)
for bk in books:
    pj=str(bk.get("工程") or "").strip()
    for x in (bk.get("行") or []):
        nm=str(x.get("name") or "").strip()
        if nm: st[(pj,nm)].add(str(x.get("status") or ""))
def bad(states): return any("无用量" not in s and "可算" not in s for s in states)
rows=[r for r in csv.DictReader(open(DEC,encoding="utf-8-sig")) if str(r["keeps_R3"])=="1"]
red=[r for r in rows if (r["project"].strip(), r["name"].strip()) in st
     and bad(st[(r["project"].strip(), r["name"].strip())])]
print("可比命中行 %d；表-05 判不可用（与匹配相关）%d 行"%(len(rows),len(red)))
def fam(name, spec="", unit=""):
    try:
        d=T.classify(name, spec, unit)
        return d.get("family"), d
    except Exception as e:
        return None, {"err":str(e)[:40]}
# 已判「档值不符」的行（D 类档值比较 + 157 清单）一律落 ③，不得算成别名能力缺口
tier_bad={(r["工程"].strip(), r["池材料"].strip()) for r in csv.DictReader(
    open(os.path.join(B, r"out\信息价\_gate\D类_档值比较_逐行.csv"), encoding="utf-8-sig"))
    if r["判定"]=="档值不符"}
tier_bad|={(r["池材料名"].strip(), r["命中信息价名"].strip()) for r in csv.DictReader(
    open(os.path.join(B, r"out\信息价\_gate\省价别名跨品目_清单.csv"), encoding="utf-8-sig"))}
print("已判档值不符/清单在册的 (工程/材料) 组合：%d"%len(tier_bad))
cat=defaultdict(list)
for r in red:
    nm=r["name"].strip(); inm=r["info_name"].strip()
    fa,_=fam(nm); fb,_=fam(inm, r["spec"], r["unit"])
    n=M.norm(nm); n2=M.strip_comprehensive(n)
    if (r["project"].strip(), nm) in tier_bad or (nm, inm) in tier_bad:
        cat["③覆盖率过宽(已判档值/品名不符)"].append((r,fa))
    elif fa and fb and fa==fb and nm!=inm:
        cat["①别名缺失(同族可打通)"].append((r,fa))
    elif n in prov_names or n2 in prov_names or inm in ("吸水砖","石屑","抗裂贴") or "石屑" in nm or "吸水砖" in nm or "抗裂贴" in nm:
        cat["②省价兜底待核"].append((r,fb))
    else:
        cat["③覆盖率过宽(跨族子串/档位)"].append((r,fa))
print("\n三列：")
for k,v in sorted(cat.items(), key=lambda x:-len(x[1])):
    print("   %-28s %3d 行"%(k,len(v)))
    for nm,c in Counter(r["name"].strip() for r,_ in v).most_common(6):
        print("        %-22s %d ×%d"%(nm[:22],c,1))
out=os.path.join(B,r"out\信息价\_gate\分叉三列_别名兜底过宽.csv")
with open(out,"w",encoding="utf-8-sig",newline="") as f:
    w=csv.writer(f); w.writerow(["列","工程","桶","表05材料名","覆盖率命中名","规格","单位","info_id","表05状态","族"])
    for k,v in cat.items():
        for r,ff in v:
            stt=st.get((r["project"].strip(), r["name"].strip()),set())
            w.writerow([k,r["project"],r["hit_scope"],r["name"],r["info_name"],r["spec"],r["unit"],r["info_id"],
                        "/".join(sorted(stt))[:26],ff])
print("\n合计 %d = %s"%(len(red)," + ".join("%s %d"%(k[0],len(v)) for k,v in cat.items())))
print("-> %s"%out)
