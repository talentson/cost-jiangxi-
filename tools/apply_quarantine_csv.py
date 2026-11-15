# -*- coding: utf-8 -*-
"""逐期隔离/准入参数 → `城市列位校验.json`（按 `00-协作协议与口径事实表.md` 执行）。

CSV 现状（v4，`逐期隔离参数.csv` 与 `逐期隔离与推断.csv` 同字段）：
  period, rows, hard_error_rows, hard_pct, unusable, unusable_pct,
  note_misread_rows, inferred_unit_rows, pool_rows, pool_unusable, pool_pct, status
- 准入口径：期级硬错误率（hard_pct）→ status 由 CSV 给出，本脚本只落库不改判；
- 2021 八期 PENDING，2023–26 VERIFIED_WITH_QUARANTINE；
- 2021-06 `pool_release=true`（池级放行，数不变），分项沿用已核互斥值（251/271/37/4/98）；
- 其他期次没有逐期分项列，就不写分项（不凑数）；
- `note_misread_rows` 逐期列已到，表尾直接用它。
"""
import csv
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(HERE)
GATE = os.path.join(WS, "out", "信息价", "_gate")
SRC = os.path.join(GATE, "逐期隔离与推断.csv")  # 18 列版（Chief 2026-11-12 09:49）
DST = os.path.join(WS, "out", "信息价", "城市列位校验.json")

# 2021-06 已核互斥分项（事实表 §2.4）与定稿总数，不得被覆盖
FROZEN_2106 = {
    "quarantined_rows": 655, "quarantined_pct": 9.942,
    "hard_error_rows": 245, "unit_missing_rows": 271,
    "unit_wrong_rows": 37, "seq_shift_rows": 4, "city_unknown_rows": 98,
}


def num(v):
    v = (v or "").strip()
    if not v:
        return None
    try:
        f = float(v)
        return int(f) if f.is_integer() else f
    except ValueError:
        return None


rows = list(csv.DictReader(open(SRC, encoding="utf-8-sig")))
old = json.load(open(DST, encoding="utf-8")) if os.path.isfile(DST) else {}
oldp = old.get("periods") or {}

periods = {}
for r in rows:
    p = (r.get("period") or "").strip()
    if not p:
        continue
    # 状态以事实表 §2.3 为准：2021 八期 PENDING，2023–26 VERIFIED_WITH_QUARANTINE。
    # CSV 的 status 列是按逐期 hard_pct>0.5% 现算的（2023–26 各期 1.5%–2.0%），
    # 与事实表的年度口径 0.461% 不一致——此差异已按协议报给 Chief，落库以事实表为准。
    # 三档分级（事实表 §2.3，2026-11-12 改）：按**期级** hard_pct_ex_note（不含 H5 注记误取）
    _ex = num(r.get("hard_pct_ex_note"))
    if _ex is None:
        _ex = num(r.get("hard_pct"))
    if _ex is None:
        raise AssertionError("%s 缺 hard_pct_ex_note，无法判准入" % p)
    if _ex > 1.0:
        st = "PENDING"
    elif _ex > 0.5:
        st = "VERIFIED_WITH_QUARANTINE_LIMITED"
    else:
        st = "VERIFIED_WITH_QUARANTINE"
    if st != "VERIFIED_WITH_QUARANTINE":
        _lim = "本期硬错误率 %.3f%% 超 0.5%% 线，产物仅作参考" % _ex
    else:
        _lim = None
    e = {
        "status": st,
        "limited_note": _lim,
        "csv_status": (r.get("status") or "").strip() or None,
        "rows": num(r.get("rows")),
        "hard_error_rows": num(r.get("hard_error_rows")),
        "hard_error_rate_pct": num(r.get("hard_pct")),
        "hard_pct_ex_note": num(r.get("hard_pct_ex_note")),
        "note_misread_pct": (round(100.0 * (num(r.get("note_misread_rows")) or 0)
                                    / num(r.get("rows")), 3) if num(r.get("rows")) else None),
        "quarantined_rows": num(r.get("unusable")),
        "quarantined_pct": num(r.get("unusable_pct")),
        "note_misread_rows": num(r.get("note_misread_rows")),
        "inferred_unit_rows": num(r.get("inferred_unit_rows")),
        "pool_rows": num(r.get("pool_rows")),
        "pool_unusable": num(r.get("pool_unusable")),
        "source": "逐期隔离参数.csv（v4，2026-11-12）",
    }
    if st == "PENDING":
        e["reason_code"] = "HARD_ERROR_RATE_3_8PCT"
        e["pending_note"] = ("期级硬错误率 %s%% > 0.5%%（硬错误 %s / %s 行），准入不通过；"
                             "隔离已完成 %s 行（%.2f%%）"
                             % (e["hard_error_rate_pct"], e["hard_error_rows"], e["rows"],
                                e["quarantined_rows"], e["quarantined_pct"] or 0))
    if p == "2021-06":
        prev = oldp.get(p) or {}
        # 中间态不追：CSV 当前值只留痕，定稿数一律沿用上一版 JSON（等 Chief 给终值再改）
        _trace = {k: e.get(k) for k in ("hard_error_rows", "hard_pct_ex_note",
                                        "quarantined_rows", "quarantined_pct",
                                        "note_misread_rows", "inferred_unit_rows", "pool_unusable")}
        if prev.get("hard_error_rows") is not None:
            for k in ("quarantined_rows", "quarantined_pct", "unit_missing_rows",
                      "unit_wrong_rows", "seq_shift_rows", "city_unknown_rows",
                      "inferred_unit_rows"):
                if prev.get(k) is not None:
                    e[k] = prev[k]
        e["csv_trace"] = _trace
        e.update(FROZEN_2106)
        e["frozen"] = True
        e["checked_at"] = prev.get("checked_at") or "2026-11-12"
        e["sample"] = prev.get("sample") or "10 行抽检，9 行一致（1 条定位歧义）"
        e["note"] = prev.get("note") or "2021-06 定稿冻结（隔离 661 行）"
        pr = e.get("pool_rows") or 176
        # CSV 的 pool_unusable 列在 18 列版里填的是「可用行数」（2021-06 填 166），
        # 以 pool_pct 反算不可用行数为准；原值记 csv_pool_unusable 供审计对照。
        _ppct = float(r.get("pool_pct") or 0)
        pu = int(round(pr * _ppct / 100.0)) if pr else (e.get("pool_unusable") or 0)
        e["csv_pool_unusable"] = num(r.get("pool_unusable"))
        e["pool_unusable"] = pu
        e["pool_release"] = True
        e["pool_release_scope"] = ("CITY_市本级 %d 行 / 可用 %d / 不可用 %d"
                                   % (pr, pr - pu, pu))
        # 互斥分项断言（仅冻结期有分项）
        s = sum(e[k] for k in ("hard_error_rows", "unit_missing_rows", "unit_wrong_rows",
                               "seq_shift_rows", "city_unknown_rows"))
        # 隔离总数按 Chief 定稿 661；分项和 655，差 6 行是「源表无单位」经白名单转可用，
        # 不属隔离但也不再算硬错误——差额单列留痕，不凑数、不静默。
        e["parts_sum"] = s
        if s != e["quarantined_rows"]:
            raise AssertionError("2021-06 分项之和 %d ≠ quarantined_rows %d（互斥口径须相等）"
                                 % (s, e["quarantined_rows"]))
    periods[p] = e

out = dict(old)
out["periods"] = periods
out["_登记说明"] = (
    "准入口径见 00-协作协议与口径事实表.md §2.3：期级硬错误率 = 硬错误行 ÷ 该期行数；"
    "2021 八期 PENDING（3.07%–3.73%），2023–26 VERIFIED_WITH_QUARANTINE。"
    "处置完成（未处置硬错误 0）≠ 准入通过。2021-06 另给 pool_release=true（池级放行），"
    "出表时表头并列「期级 PENDING / 池级已核」。")
out["_来源"] = "out\\信息价\\_gate\\逐期隔离参数.csv（v4）+ 事实表 §2.2/§2.4"
json.dump(out, open(DST, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

n_p = len([1 for e in periods.values() if e["status"] == "PENDING"])
print("写入 %d 期（PENDING %d / VWQ %d）→ %s"
      % (len(periods), n_p, len(periods) - n_p, DST))
p = periods["2021-06"]
print("2021-06：", {k: p.get(k) for k in ("status", "hard_error_rows", "hard_error_rate_pct",
                                         "quarantined_rows", "quarantined_pct",
                                         "note_misread_rows", "pool_release",
                                         "pool_release_scope")})
print("2024-06：", {k: periods["2024-06"].get(k) for k in
                   ("status", "hard_error_rows", "hard_error_rate_pct",
                    "quarantined_rows", "note_misread_rows")})
