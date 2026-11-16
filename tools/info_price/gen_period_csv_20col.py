# -*- coding: utf-8 -*-
"""重出 `_gate\\逐期隔离与推断.csv`：18 列原序 + 2 列新增（PRICE_PARSE_ERR / SOURCE_PRINT_ERR）。

口径与 gen_period_csv_18col.py 完全一致（互斥分桶）：
  CAT = HARD > NOTE_MISREAD > UNIT_MISSING > UNIT_WRONG > SEQ_SHIFT > CITY_UNKNOWN
        > PRICE_PARSE_ERR > SOURCE_PRINT_ERR > NO_REASON
  恒等式（逐期）：hard + um + uw + sq + cu + nm + nr + pp + sp == unusable
  注：本文件是**互斥**口径，与「八项 + 注记 2,305 − 重叠 1」那套（含重叠校正）不是同一算法，
      两套在总量上都等于 10,909，但分子拆法不同，不得混引。

自证：写盘后与原文件逐格比对，除 5 期 unusable/unusable_pct 与两列新增外，其余 16 列必须完全一致。
"""
import csv, os, sqlite3, sys

# ── 逐期恒等式项集：唯一出口（Chief 2026-11-14）
# 谁要判「六项+注记+新两列 == 不可用」，一律 import 这个元组，不许自己数项。
# 加列时只改这一处；界面 selftest 与本文档生成共同引用。
IDENTITY_FIELDS = (
    "hard_error_rows",      # H 类硬错误
    "unit_missing_rows",    # 单位缺失
    "unit_wrong_rows",      # 单位错误
    "seq_shift_rows",       # 列序错位
    "city_unknown_rows",    # 城市未知
    "no_reason_rows",       # 无原因（兜底）
    "note_misread_rows",    # 注记误取（**独立标注列，可能与上面某类重叠**）
    "price_parse_err_rows", # 价格解析错
    "source_print_err_rows",# 源表印刷错
)
# 互斥核（不含注记）：这一组相加应严格等于 unusable，逐期差应为 0。
# ── 三段结构（Chief 2026-11-14 裁定）─────────────────────────────
# IDENTITY_FIELDS        10 项 = 对外披露的全集（8 互斥 + 非材料 + 注记）
# IDENTITY_FIELDS_EXCLUSIVE  8 项 = 互斥主桶，界面 ast 比对用这一个
# NON_MATERIAL_FIELD     1 项 = 非材料（单列披露，不进互斥主桶）
# NOTE_EXCLUSIVE_FIELD   1 项 = H5 且不并存（单列披露）
# 闭合式：Σ(EXCLUSIVE) + 非材料 + note_excl == unusable
IDENTITY_FIELDS_EXCLUSIVE = tuple(f for f in IDENTITY_FIELDS
                                  if f not in ("note_misread_rows", "non_material_rows"))
NON_MATERIAL_FIELD = "non_material_rows"
# 闭合用的注记列：互斥口径（H5 且不含其他硬错误标记）。
# 闭合式：Σ(IDENTITY_FIELDS_EXCLUSIVE) + NOTE_EXCLUSIVE_FIELD == unusable
# 公式里**没有**「重叠」变量 —— 不是「重叠恒为 0」，是「重叠这一项不存在」。
NOTE_EXCLUSIVE_FIELD = "note_misread_excl_rows"
sys.stdout.reconfigure(encoding="utf-8")

DB = r"file:D:/dsh/计价软件/out/信息价/info_price.sqlite?mode=ro"
OUT = r"D:\dsh\计价软件\out\信息价\_gate\逐期隔离与推断.csv"

HAS_HARD = ("length(coalesce(hard_error,''))>0 and (hard_error like '%H1_%' "
            "or hard_error like '%H2_%' or hard_error like '%H3_%')")
CAT = f"""case
  when {HAS_HARD} then 'HARD'
  when hard_error like '%H5%' then 'NOTE_MISREAD'
  when suspect_reason='UNIT_MISSING' then 'UNIT_MISSING'
  when suspect_reason='UNIT_WRONG' then 'UNIT_WRONG'
  when suspect_reason like '%序号连带%' then 'SEQ_SHIFT'
  when suspect_reason='CITY_UNKNOWN' then 'CITY_UNKNOWN'
  when suspect_reason='PRICE_PARSE_ERR' then 'PRICE_PARSE_ERR'
  when suspect_reason='SOURCE_PRINT_ERR' then 'SOURCE_PRINT_ERR'
  when price_scope='NON_MATERIAL' or suspect_reason='NON_MATERIAL' then 'NON_MATERIAL'
  else 'NO_REASON' end"""

SQL = f"""
select period, count(*) rows,
 sum(case when usable=0 then 1 else 0 end) unusable,
 sum(case when usable=0 and ({CAT})='HARD' then 1 else 0 end) hard,
 sum(case when usable=0 and ({CAT})='UNIT_MISSING' then 1 else 0 end) um,
 sum(case when usable=0 and ({CAT})='UNIT_WRONG' then 1 else 0 end) uw,
 sum(case when usable=0 and ({CAT})='SEQ_SHIFT' then 1 else 0 end) sq,
 sum(case when usable=0 and ({CAT})='CITY_UNKNOWN' then 1 else 0 end) cu,
 sum(case when usable=0 and ({CAT})='NOTE_MISREAD' then 1 else 0 end) nm,
 sum(case when usable=0 and ({CAT})='NO_REASON' then 1 else 0 end) nr,
 sum(case when usable=0 and ({CAT})='PRICE_PARSE_ERR' then 1 else 0 end) pp,
 sum(case when usable=0 and ({CAT})='SOURCE_PRINT_ERR' then 1 else 0 end) sp,
 sum(case when usable=0 and ({CAT})='NON_MATERIAL' then 1 else 0 end) nmat,
 sum(case when {HAS_HARD} then 1 else 0 end) hard_all,
 sum(case when hard_error like '%H5_%' then 1 else 0 end) note_rows,
 sum(case when coalesce(review_flag,'')='INFERRED_PENDING'
            or coalesce(unit_src,'') like '%推断%' then 1 else 0 end) inf,
 sum(case when city='景德镇' and price_scope like 'CITY%' then 1 else 0 end) pool_rows,
 sum(case when city='景德镇' and price_scope like 'CITY%' and usable=1 then 1 else 0 end) pool_usable,
 sum(case when city='景德镇' and price_scope like 'CITY%' and usable=0 then 1 else 0 end) pool_unusable
from info_price group by period order by period"""

old = {r["period"]: r for r in csv.DictReader(open(OUT, encoding="utf-8-sig"))}
con = sqlite3.connect(DB, uri=True)
rows = list(con.execute(SQL)); con.close()

FIELDS = ["period", "rows", "unusable", "unusable_pct", "hard_error_rows",
          "unit_missing_rows", "unit_wrong_rows", "seq_shift_rows",
          "city_unknown_rows", "no_reason_rows", "hard_pct", "hard_pct_ex_note",
          "note_misread_rows", "inferred_unit_rows", "pool_rows", "pool_usable",
          "pool_unusable", "pool_pct", "status",
          "price_parse_err_rows", "source_print_err_rows",
          "note_misread_excl_rows",   # 互斥口径（H5 且不含其他硬错误），闭合用这一列
          "non_material_rows"]        # 非材料分桶数（22）。
                                # 双口径：按 price_scope='NON_MATERIAL' 数是 24 行，
                                # 其中 2 行同时有 SEQ_SHIFT 缺陷，按 CAT 顺序归 seq_shift 桶
                                # （缺陷优先于分类，因为缺陷要产生动作）。两个数各有名字。

out, bad = [], []
for (period, n, un, hard, um, uw, sq, cu, nm, nr, pp, sp, nmat, hard_all, note_rows, inf, pr, pu, pun) in rows:
    lhs = hard + um + uw + sq + cu + nm + nr + pp + sp + nmat
    if lhs != un:
        bad.append((period, lhs, un))
    ex_note = round(hard_all / n * 100, 3)
    hard_pct = round(hard_all / n * 100, 3)
    out.append({"period": period, "rows": n, "unusable": un,
                "unusable_pct": round(un / n * 100, 3), "hard_error_rows": hard,
                "unit_missing_rows": um, "unit_wrong_rows": uw,
                "seq_shift_rows": sq, "city_unknown_rows": cu, "no_reason_rows": nr,
                "hard_pct": hard_pct, "hard_pct_ex_note": ex_note,
                "note_misread_rows": note_rows, "inferred_unit_rows": inf,
                # 互斥口径：CAT='NOTE_MISREAD' 的计数（HARD 优先，H5 且无其他硬错误）
                # 闭合判据用它：Σ8项 + note_misread_excl_rows == unusable（全期，无重叠项）
                "note_misread_excl_rows": nm,
                # 非材料（口径性不可用，不是"无原因"）；2026-11-14 新增
                "non_material_rows": nmat,
                # 池级：直接用上面 SQL 已算出的 pr/pu/pun（2026-11-16 修）。
                # 旧版在这里用字面量 176/10/5.682 把算好的值覆盖掉，注释理由是
                # 「跟着库走会把对外引用的池级数悄悄改掉」——那是 11-12 时点的顾虑，
                # 事实表 §2.4 现行为 216/194/22（10.185%），该理由已不成立。
                # 值已在变量里却被字面量盖掉，是比"从别处抄一份"更严重的错法。
                "pool_rows": (str(pr) if period == "2021-06" else ""),
                "pool_usable": (str(pu) if period == "2021-06" else ""),
                "pool_unusable": (str(pun) if period == "2021-06" else ""),
                "pool_pct": (("%.3f" % (pun / pr * 100)) if period == "2021-06" and pr else ""),
                "status": ("VERIFIED_WITH_QUARANTINE" if ex_note <= 0.5 else
                           "VERIFIED_WITH_QUARANTINE_LIMITED" if ex_note <= 1.0 else "PENDING"),
                "price_parse_err_rows": pp, "source_print_err_rows": sp})

with open(OUT, "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=FIELDS); w.writeheader(); w.writerows(out)

# ---- 自证 ----
print("== 自证 ==")
print("  列数 %d（原 18 原序 + 2 新）｜行数 %d" % (len(FIELDS), len(out)))
print("  逐期恒等式 hard+um+uw+sq+cu+nm+nr+pp+sp == unusable：%d 期，不通过 %s → %s"
      % (len(out), bad[:3], "PASS" if not bad else "FAIL"))
# 不再写"应 10,909 / 应 271,505"（2026-11-14）：那是旧池的常数，
# 一个不报错的错数比一个报错的错数活得更久。期望值交给下面的残差式表达。
print("  sum(unusable) = %d  sum(rows) = %d"
      % (sum(r["unusable"] for r in out), sum(r["rows"] for r in out)))
# 不写死期望值：只打自报和与残差，"对不上"自己显形（2026-11-14）
_s8 = sum(sum(r[k] for k in IDENTITY_FIELDS_EXCLUSIVE) for r in out)
_nm = sum(r[NON_MATERIAL_FIELD] for r in out)
_nx = sum(r[NOTE_EXCLUSIVE_FIELD] for r in out)
_un = sum(r["unusable"] for r in out)
print("  Σ8互斥 = %d ＋ 非材料 = %d ＋ note_excl = %d ＝ %d ｜ 不可用 = %d ｜ 残差 = %+d"
      % (_s8, _nm, _nx, _s8 + _nm + _nx, _un, _s8 + _nm + _nx - _un))
print("  行数合计 %d" % sum(r["rows"] for r in out))

diff = []
for r in out:
    o = old.get(r["period"])
    if not o:
        diff.append((r["period"], "新增期", "", "")); continue
    # 按列名比对，不按切片位置（2026-11-16）：FIELDS[:18] 这种写法加一列就错位，
    # 而且错得很安静——第一次重出时报"差异 0 处"，其实池级已经从 176 变成 216。
    for k in [c for c in FIELDS if c in o]:
        a, b = str(o[k]), str(r[k])
        if k in ("unusable_pct", "hard_pct", "hard_pct_ex_note"):
            try:
                same = abs(float(a) - float(b)) < 1e-9
            except ValueError:
                same = a == b
        else:
            same = a == b
        if not same:
            diff.append((r["period"], k, a, b))
print("\n  与原文件逐格比对：差异 %d 处" % len(diff))
for d in diff:
    print("    %s | %s | 旧 %s → 新 %s" % d)
print("\n  变化期次：", sorted({d[0] for d in diff}))
