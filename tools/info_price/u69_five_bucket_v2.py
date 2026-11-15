# -*- coding: utf-8 -*-
"""五档 v2（等批次定稿后一条命令出件；本版默认 dry-run 不落盘）
   版本字段不另写字符串，直接引用 gen_material_diff.BUCKET_TABLE_VERSION（文书写域常量）
   出件附：依据产物 sha8 + 生成时刻；输出落 _变体/<tag>/，不覆盖 _gate 汇总件"""
import argparse, hashlib, json, os, sys, time
sys.stdout.reconfigure(encoding="utf-8")
B=r"D:\dsh\计价软件"
sys.path.insert(0, os.path.join(B,"tools","reports"))
try:
    import gen_material_diff as G
    VER=G.BUCKET_TABLE_VERSION
except Exception as e:
    VER="(取不到 gen_material_diff.BUCKET_TABLE_VERSION: %s)"%e
print("版本常量：", VER)
BUCKETS={"归属不符","无市本级价","别名缺失","规格档不符","单位跨量纲","品目不同·未定性"}
ap=argparse.ArgumentParser()
ap.add_argument("--tag", default="")
ap.add_argument("--book", default="合盛路")
ap.add_argument("--write", action="store_true")
a=ap.parse_args()
# 取该本产物
cand=None
# 只认正式目录 out\projects\real，排除 _变体/_tag/沙箱（今天栽过一次：抓到 _变体 的 11-12 旧件）
hits=[]
for root,_,fs in os.walk(os.path.join(B,"out","projects","real")):
    if any(x in root for x in ("_变体","_tag","沙箱","_bak")): continue
    for f in fs:
        if f.startswith("表-05_") and f.endswith(".json") and a.book in f and "_变体" not in f:
            hits.append(os.path.join(root,f))
cand=sorted(hits, key=os.path.getmtime)[-1] if hits else None
if not cand:
    print("未找到 %s 的表-05 产物"%a.book); sys.exit(2)
raw=open(cand,"rb").read()
sha=hashlib.sha256(raw).hexdigest()[:8].upper()
d=json.loads(raw.decode("utf-8"))
print("依据产物：%s  sha8=%s  mtime=%s"%(os.path.basename(cand),sha,
      time.strftime("%m-%d %H:%M:%S", time.localtime(os.path.getmtime(cand)))))
from collections import Counter
c=Counter(); calc=0
for x in (d.get("行") or []):
    st=str(x.get("status") or "")
    if "可算" in st: calc+=1; continue
    if "无用量" in st or "非材料" in st: continue
    c[st]+=1
print("\n当前状态词分布：")
for k,v in c.most_common(): print("   %-30s %d"%(k[:30],v))
print("   合计 %d ｜ 可算 %d"%(sum(c.values()),calc))
run_id=""
try:
    mk=json.load(open(os.path.join(B,"out","reports","表05_批次标记.json"),encoding="utf-8"))
    # 唯一事实源 = 顶层 d["run_id"]（Chief 2026-11-14 定）；镜像与嵌套仅作回落，
    # 三者不一致时以顶层为准并在 stderr 提示 —— 不静默取第一个非空值
    top=mk.get("run_id"); bs=(mk.get("批次状态") or {}) if isinstance(mk.get("批次状态"),dict) else {}
    mirror=bs.get("run_id"); nested=(bs.get("本批") or {}).get("run_id") if isinstance(bs.get("本批"),dict) else None
    run_id=str(top or mirror or nested or "")
    if top and len({str(x) for x in (top,mirror,nested) if x})>1:
        sys.stderr.write("WARN run_id 三处不一致 top=%r mirror=%r nested=%r，取顶层\n"%(top,mirror,nested))
except Exception: pass
prov_total=None
pf=d.get("分口径价差合计") or {}
prov_total=float(pf.get("PROVINCE_全省")) if pf.get("PROVINCE_全省") not in (None,"") else None
out={"未覆盖五档版本":VER,
     "覆盖范围":"仅 %s 一本；其余 12 本五档未纳入本件（界面接口只读本文件）。注意 63 + 11 = 74 是**本表**的需计价行数，不是 13 本合计"%a.book,
     "依据产物":{"文件":os.path.basename(cand),"sha8":sha,"run_id":run_id,
                 "mtime":time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(os.path.getmtime(cand))),
                 "PROVINCE_total":prov_total,
                 "CITY_total":float(pf.get("CITY_市本级")) if pf.get("CITY_市本级") not in (None,"") else None},
     "状态词分布":dict(c),"可算":calc,"合计":sum(c.values())}
if not a.write:
    print("\n[dry-run] 未落盘。加 --write --tag <tag> 才写 _变体/<tag>/")
else:
    dst=os.path.join(B,"out","信息价","_变体",a.tag or "五档v2")
    os.makedirs(dst,exist_ok=True)
    p=os.path.join(dst,"表05_%s_未覆盖五档_v2.json"%a.book)
    json.dump(out,open(p,"w",encoding="utf-8"),ensure_ascii=False,indent=2)
    print("\n-> %s"%p)
    print("注意：_gate 汇总件未覆盖（等批次定稿后由文书收敛三处脚本再统一写）")
