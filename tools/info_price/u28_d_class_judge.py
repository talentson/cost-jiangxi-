# -*- coding: utf-8 -*-
"""D 类（池有档 × 信息有档，148 行）档值比较 —— 机械判据四条：
  ① 归一后字符串相等 -> 同档
  ② 型号模式 `[A-Za-z]+-?\\d+`：前缀与数字都相同 -> 同档（尾字母变体记 note，不判死）
  ③ 尺寸数值元组相同 -> 同档（×、*、x 归一）
  ④ 其余 -> 档值不符（含范围式 ≤1200 vs 具体档、SMA vs AC、尺寸元组不同）
  必须绿：AC-20C ← AC---20（28 行）、AC-13(SBS改性）← AC-13（1 行）
  必须红：SMA-13 ← AC-13（12 行）、(宽+高mm)≤1200 ← 50*25（2 行）、石质立缘石（105 行）
"""
import csv, os, re, sqlite3, sys
from collections import Counter
sys.stdout.reconfigure(encoding="utf-8")
G=r"D:\dsh\计价软件\out\信息价\_gate"; DB=r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
FW={"×":"x","*":"x","X":"x","（":"(","）":")","，":",","－":"-","—":"-","–":"-","μ":"u","φ":"φ"}
def norm(s):
    s=(s or "").strip()
    for a,b in FW.items(): s=s.replace(a,b)
    s=re.sub(r"\s+","",s)
    s=re.sub(r"-{2,}","-",s)
    s=re.sub(r"(?<=\d)(mm|cm|m)(?=$|\)|,)", "", s)     # 去掉紧跟数字的单位后缀
    return s.lower()
def model(s):
    m=re.findall(r"([a-z]{2,})-?(\d+)", norm(s))
    return [(a,int(b)) for a,b in m]
def nums(s):
    return tuple(re.findall(r"\d+(?:\.\d+)?", norm(s)))
def judge(pool_sp, info_sp):
    a,b=norm(pool_sp), norm(info_sp)
    if not a or not b: return ("无档不可比", "任一侧空")
    if a==b: return ("同档", "归一后相等")
    if "x" not in a and "x" not in b:
        ma,mb=model(a),model(b)
        if ma and mb:
            pa,na=ma[0]; pb,nb=mb[0]
            if pa==pb and na==nb:
                tail_a=re.sub(r"^[a-z]+-?\d+","",a); tail_b=re.sub(r"^[a-z]+-?\d+","",b)
                note="型号同档，尾缀差异 %r/%r"%(tail_a,tail_b) if tail_a!=tail_b else "型号同档"
                return ("同档", note)
            if pa!=pb and na==nb:
                return ("档值不符", "型号系列不同 %s vs %s"%(pa,pb))
            return ("档值不符", "型号数字不同 %s%s vs %s%s"%(pa,na,pb,nb))
    if "x" in a and "x" in b:
        na,nb=nums(a),nums(b)
        if na and nb and tuple(sorted(na))==tuple(sorted(nb)): return ("同档","尺寸元组相同")
        return ("档值不符","尺寸元组不同 %s vs %s"%(na,nb))
    if "x" in a and "x" not in b: return ("档值不符","池为尺寸档、信息为型号档")
    return ("档值不符","不可比 %r vs %r"%(a,b))
con=sqlite3.connect("file:"+DB.replace("\\","/")+"?mode=ro",uri=True)
rows=[r for r in csv.DictReader(open(os.path.join(G,"覆盖率v3_逐行分解.csv"),encoding="utf-8-sig"))
      if r["hit_scope"] in ("CITY","PROV") and str(r["keeps_R3"])=="1" and (r["spec"] or "").strip()]
info={}
for r in rows:
    iid=(r["info_id"] or "").strip()
    if iid.isdigit() and int(iid) not in info:
        info[int(iid)]=con.execute("select id,name,ifnull(spec,''),ifnull(unit,''),price,city from info_price where id=?",(int(iid),)).fetchone()
out=[]; cnt=Counter()
for r in rows:
    iid=(r["info_id"] or "").strip(); q=info.get(int(iid)) if iid.isdigit() else None
    isp=(q[2] if q else "")
    v,note=judge(r["spec"], isp)
    cnt[(v, r["name"].strip())]+=1
    cnt[(v,"__all__")]+=1
    out.append(dict(工程=r["project"],池材料=r["name"],池规格=r["spec"].strip(),单位=r["unit"],
                    信息价名=(q[1] if q else ""),信息规格=isp,info_id=iid,判定=v,依据=note))
print("D 类 %d 行判定："%len(out))
for v in ("同档","档值不符","无档不可比"):
    print("   %-8s %d 行"%(v, cnt[(v,"__all__")]))
print("\n按池材料：")
seen=set()
for (v,nm),c in sorted(cnt.items(), key=lambda x:(-x[1],x[0])):
    if nm=="__all__": continue
    print("   %-14s %-8s %d 行"%(nm[:14], v, c))
p=os.path.join(G,"D类_档值比较_逐行.csv")
with open(p,"w",encoding="utf-8-sig",newline="") as f:
    w=csv.DictWriter(f,fieldnames=list(out[0].keys())); w.writeheader(); w.writerows(out)
g=sum(c for (v,n),c in cnt.items() if v=="同档" and n=="__all__")
b=sum(c for (v,n),c in cnt.items() if v=="档值不符" and n=="__all__")
asrts=[("AC-20C←AC---20 必须绿(28)", cnt[("同档","中粒式沥青混凝土")]==28, cnt[("同档","中粒式沥青混凝土")]),
       ("SMA-13←AC-13 必须红(12)", cnt[("档值不符","细粒式沥青混凝土")]>=12, cnt[("档值不符","细粒式沥青混凝土")]),
       ("桥架≤1200←50*25 必须红(2)", cnt[("档值不符","电缆桥架")]==2, cnt[("档值不符","电缆桥架")]),
       ("石质立缘石 105 必须红", cnt[("档值不符","石质立缘石 350×150")]+cnt[("档值不符","石质立缘石")]==105,
        cnt[("档值不符","石质立缘石 350×150")]+cnt[("档值不符","石质立缘石")]),
       ("同档+不符 ==148", g+b==148, (g,b))]
print("\n== 断言 ==")
for n,ok,v in asrts: print("   %s %-30s 实测=%s"%("PASS" if ok else "FAIL",n,v))
print("\n-> %s"%p)
print("D 类结论：同档 %d 行（保留命中）／档值不符 %d 行（必须剔出可用集）"%(g,b))
