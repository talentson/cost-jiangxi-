# -*- coding: utf-8 -*-
"""① mmm2 144 行补 UNIT_CELL_MERGE（价格量级排除 mm²）
   ② 归一幂等断言 f(f(x))==f(x)，并把误改 88,608 行的根因写进注释
"""
import sqlite3, sys
from collections import Counter
sys.stdout.reconfigure(encoding="utf-8")
DB=r"D:\dsh\计价软件\out\信息价\info_price.sqlite"

# ── 归一根因备忘（写进脚本，供后人） ──────────────────────────────
# 2026-11-14 事故：u48 用「unit 原文」重算 unit_norm，把 88,608 行改坏。
# 根因不是 SQL 写错，是**归一函数被换成了简化版**：
#   · 既有 unit_norm 由带中文映射表的归一函数产生（米→m、只→个、吨→t、平方米→m2）
#   · u48 里的 norm_unit 只处理 ㎡/m²/立方米，于是把已是 'm' 的值按 '米' 算回去，
#     等于**拿旧值当原文又归一了一次**，方向错了。
# 规矩：① 重算 unit_norm 必须复用原归一函数，不许临时写简化版；
#      ② 归一函数必须幂等 f(f(x))==f(x)，跑前自测；③ 覆盖前先备份并对 id 逐行 diff。
UNIT_MAP={"米":"m","m":"m","平方米":"m2","m2":"m2","㎡":"m2","m²":"m2","n²":"m2","mmm2":"m2",
          "立方米":"m3","m3":"m3","m³":"m3","吨":"t","t":"t","公斤":"kg","kg":"kg","只":"个","个":"个"}
def norm_unit(u):
    s=(u or "").strip()
    if s in UNIT_MAP: return UNIT_MAP[s]
    t=s.lower().replace("㎡","m2").replace("m²","m2").replace("m³","m3").replace("m3","m3")
    t=t.replace("²","2").replace("³","3")   # 兜底：任何上标都归一，保证幂等
    return t
def idem_selftest(vals):
    bad=[v for v in vals if norm_unit(norm_unit(v))!=norm_unit(v)]
    print("② 幂等自测 f(f(x))==f(x)：样本 %d ｜ 失败 %d %s"%(len(vals),len(bad),bad[:5]))
    return not bad

con=sqlite3.connect(DB); cur=con.cursor()
vals=[r[0] for r in cur.execute("select distinct ifnull(unit,'') from info_price limit 2000")]
ok=idem_selftest(vals)
n=cur.execute("""update info_price set struct_suspect=1, struct_reason='UNIT_CELL_MERGE',
    spec_note=ifnull(spec_note,'')||?
    where unit='mmm2'""",
    ('；单位格吸收规格里的 mm 与 m2 粘连；价格量级 97~235 元排除 mm²（若为 mm² 则每 m² 逾亿元）',)).rowcount
con.commit()
print("① mmm2 补 UNIT_CELL_MERGE：%d 行"%n)
for r in cur.execute("select id,name,unit,unit_norm,struct_reason from info_price where unit='mmm2' limit 3"):
    print("   id=%s %-16s unit=%s norm=%s reason=%s"%r)
print("\n幂等断言结果：%s"%("PASS" if ok else "FAIL"))
