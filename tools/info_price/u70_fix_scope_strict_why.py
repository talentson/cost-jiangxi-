# -*- coding: utf-8 -*-
"""修 `out\\信息价\\城市列位校验.json` 里 2021-06 `scope_strict_withdrawn` 的两条错误归因。

背景（2026-11-14 回原图核对）：p76 是「六、油漆、化工五金及其它」的续页，
p77 是章节「市政材料」，**两页都没有城市名**，所以原写的「p76/p77 南昌单市表」
不成立。真实理由是这两条本来就是全省口径价（city='全省'、level=1），
按市区严格档撤出是口径问题，不是版式问题。

幂等：只改 why/why_basis 两键，重复跑结果一致；改前打印分布，改后打印逐条。
"""
import json
import shutil
import sys
from collections import Counter

sys.stdout.reconfigure(encoding="utf-8")

P = r"D:\dsh\计价软件\out\信息价\城市列位校验.json"
BAK = r"D:\dsh\计价软件\out\信息价\_gate\_bak_城市列位校验_20261116.json"

FIX = {
    148795: ("全省口径价，非本市口径（p76 为「六、油漆、化工五金及其它」续页，页内无城市名）",
             "2026-11-14 回原图核对 p76：章节续页，无城市名；该行 city='全省'、level=1"),
    148821: ("全省口径价，非本市口径（p77 为章节「市政材料」，页内无城市名）",
             "2026-11-14 回原图核对 p77：章节页，无城市名；该行 city='全省'、level=1"),
}

doc = json.load(open(P, encoding="utf-8"))
p = doc["periods"]["2021-06"]
rows = p.get("scope_strict_withdrawn") or []
print("改前 why 分布：", dict(Counter(r.get("why") for r in rows)))

changed, skipped = [], []
for r in rows:
    fid = r.get("id")
    if fid in FIX:
        why, basis = FIX[fid]
        if r.get("why") == why and r.get("why_basis") == basis:
            skipped.append(fid)
        else:
            r["why"], r["why_basis"] = why, basis
            changed.append(fid)
    else:
        skipped.append(fid)

print("改动：", changed, "未动：", skipped)

if changed:
    shutil.copy2(P, P + ".beforewhy.bak")
    json.dump(doc, open(P, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("已写回（备份 %s.beforewhy.bak）" % P)
else:
    print("幂等：无可改，未写盘")

doc = json.load(open(P, encoding="utf-8"))
for r in doc["periods"]["2021-06"]["scope_strict_withdrawn"]:
    print("  id=%s page=%s city=%s why=%s" % (r.get("id"), r.get("page"),
                                              r.get("city"), r.get("why")))
q = doc["periods"]["2021-06"]
print("\n2021-06 关键字段：")
for k in ("rows", "hard_error_rows", "hard_pct_ex_note", "quarantined_rows",
          "quarantined_pct", "unit_missing_rows", "unit_wrong_rows", "seq_shift_rows",
          "city_unknown_rows", "no_reason_rows", "price_parse_err_rows",
          "source_print_err_rows", "non_material_rows", "note_misread_excl_rows",
          "note_misread_rows", "parts_sum",
          "pool_rows", "pool_usable", "pool_unusable", "pool_pct",
          "pool_release_scope", "source"):
    print("  %-24s %s" % (k, q.get(k)))
s = sum(q[k] for k in ("hard_error_rows", "unit_missing_rows", "unit_wrong_rows",
                       "seq_shift_rows", "city_unknown_rows", "no_reason_rows",
                       "price_parse_err_rows", "source_print_err_rows"))
tot = s + q["non_material_rows"] + q["note_misread_excl_rows"]
print("  闭合：Σ8互斥 %d + 非材料 %d + 注记互斥 %d = %d ; quarantined_rows=%d ; 差=%d"
      % (s, q["non_material_rows"], q["note_misread_excl_rows"], tot,
         q["quarantined_rows"], tot - q["quarantined_rows"]))
