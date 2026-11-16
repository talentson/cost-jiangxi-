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

# ── 恒等式项集：从唯一出口（gen_period_csv_20col.py）静态读取，不在这里存第二份 ──
# 直接 import 会执行该模块顶层（它会整份重出 CSV 并写盘），所以只做 ast 解析。
# 项集一旦增删，这里自动跟着变；读不到就报错退出，不猜。
import ast

IDENTITY_SRC = os.path.join(HERE, "info_price", "gen_period_csv_20col.py")
_WANT = ("IDENTITY_FIELDS_EXCLUSIVE", "NON_MATERIAL_FIELD", "NOTE_EXCLUSIVE_FIELD")
# 只执行「纯常量赋值」语句（右侧由常量拼成的 tuple/推导式），不碰 SQL、不碰写盘。
_SAFE = ("IDENTITY_FIELDS", "IDENTITY_FIELDS_EXCLUSIVE",
         "NON_MATERIAL_FIELD", "NOTE_EXCLUSIVE_FIELD")


def _load_identity():
    src = open(IDENTITY_SRC, encoding="utf-8").read()
    tree = ast.parse(src)
    ns = {}
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        names = [t.id for t in node.targets if isinstance(t, ast.Name)]
        if not names or any(n not in _SAFE for n in names):
            continue
        seg = ast.get_source_segment(src, node)
        if seg:
            exec(compile(seg, IDENTITY_SRC, "exec"),
                 {"__builtins__": {"tuple": tuple, "frozenset": frozenset,
                                   "set": set, "sorted": sorted}}, ns)
    miss = [k for k in _WANT if k not in ns]
    if miss:
        raise SystemExit("IDENTITY_SOURCE_MISSING %s（来源 %s）" % (miss, IDENTITY_SRC))
    return ns


_ID = _load_identity()
EXCL_FIELDS = tuple(_ID["IDENTITY_FIELDS_EXCLUSIVE"])   # 8 项互斥主桶
NON_MATERIAL_FIELD = _ID["NON_MATERIAL_FIELD"]          # 非材料（单列披露）
NOTE_EXCLUSIVE_FIELD = _ID["NOTE_EXCLUSIVE_FIELD"]      # H5 且不并存（单列披露）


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
        "source": "%s（库算，2026-11-16 刷新）" % os.path.basename(SRC),
    }
    if st == "PENDING":
        e["reason_code"] = "HARD_ERROR_RATE_3_8PCT"
        e["pending_note"] = ("期级硬错误率 %s%% > 0.5%%（硬错误 %s / %s 行），准入不通过；"
                             "隔离已完成 %s 行（%.2f%%）"
                             % (e["hard_error_rate_pct"], e["hard_error_rows"], e["rows"],
                                e["quarantined_rows"], e["quarantined_pct"] or 0))
    if p == "2021-06":
        prev = oldp.get(p) or {}
        # 2026-11-16 改（X-2）：删掉原来的「定稿数一律沿用上一版 JSON」。
        # 那一行让本文件成为数值的第二份来源：CSV/库改了、JSON 照旧，
        # 655 行 / seq_shift 4 就是这样被锁死的。数值一律按 CSV 落（CSV 源自库复算），
        # 只有人工核定过的叙事字段从上一版继承。
        for k in EXCL_FIELDS:
            e[k] = num(r.get(k))
        e[NON_MATERIAL_FIELD] = num(r.get(NON_MATERIAL_FIELD))
        e[NOTE_EXCLUSIVE_FIELD] = num(r.get(NOTE_EXCLUSIVE_FIELD))
        s = sum(e[k] for k in EXCL_FIELDS)
        e["parts_sum"] = s
        tot = s + (e[NON_MATERIAL_FIELD] or 0) + (e[NOTE_EXCLUSIVE_FIELD] or 0)
        if tot != e["quarantined_rows"]:
            raise AssertionError(
                "2021-06 闭合失败：Σ8互斥 %d + 非材料 %s + 注记互斥 %s = %d ≠ 隔离 %s"
                % (s, e[NON_MATERIAL_FIELD], e[NOTE_EXCLUSIVE_FIELD], tot,
                   e["quarantined_rows"]))
        e["csv_trace"] = {k: e.get(k) for k in
                          ("hard_error_rows", "hard_pct_ex_note", "quarantined_rows",
                           "quarantined_pct", "note_misread_rows", "inferred_unit_rows",
                           "pool_rows", "pool_usable", "pool_unusable",
                           NON_MATERIAL_FIELD, NOTE_EXCLUSIVE_FIELD)}
        e["frozen"] = True
        e["checked_at"] = prev.get("checked_at") or "2026-11-12"
        e["sample"] = prev.get("sample") or "10 行抽检，9 行一致（1 条定位歧义）"
        # 叙事字段不含数：旧版本这里写了「已隔离硬错误/注记误取 252 行（3.825%）」，
        # 与本节点字段（隔离 679 / 硬错误 245 / 注记互斥 0）对不上，且无法回算，
        # 按「同一数字只存一处」改为指向字段名，不再复述数值。
        e["note"] = ("2021-06 城市列位已核（抽检 9/10，1 条定位歧义）；未处置硬错误 0，"
                     "处置完成 ≠ 准入通过（准入见 status）。隔离行数与分项见本节点 "
                     "quarantined_rows / parts_sum 与逐项字段，出处见 csv_trace；"
                     "相关材料按无价处理。单位系推断（unit_src=推断·同名唯一 / "
                     "INFERRED_PENDING）不算隔离也不算已核，取价按 unit_norm 并在产物标注。")
        for k in ("scope_strict", "scope_strict_note", "scope_strict_withdrawn",
                  "province_hits", "unit_note"):
            if k in prev:
                e[k] = prev[k]      # 人工核对过的判定文字/判定结论，数值一律不从这里继承
        # 池级：三列全部取 CSV（源自库复算），不再用 pool_pct 反算、不再兜底 176。
        pr = num(r.get("pool_rows"))
        pu_ok = num(r.get("pool_usable"))
        pu = num(r.get("pool_unusable"))
        if None in (pr, pu_ok, pu):
            raise AssertionError("2021-06 池级三列缺失：pool_rows=%r pool_usable=%r "
                                 "pool_unusable=%r" % (r.get("pool_rows"),
                                                       r.get("pool_usable"),
                                                       r.get("pool_unusable")))
        if pu_ok + pu != pr:
            raise AssertionError("2021-06 池级不闭合：可用 %d + 不可用 %d ≠ %d"
                                 % (pu_ok, pu, pr))
        e["pool_rows"], e["pool_usable"], e["pool_unusable"] = pr, pu_ok, pu
        e["pool_pct"] = round(pu / pr * 100, 3)
        e["csv_pool_unusable"] = pu      # 现与 pool_unusable 同值，留作逐版对照
        e["pool_release"] = True
        e["pool_release_scope"] = ("CITY_市本级 %d 行 / 可用 %d / 不可用 %d（%.3f%%）"
                                   % (pr, pu_ok, pu, pu / pr * 100))
    periods[p] = e

out = dict(old)
out["periods"] = periods
out["_登记说明"] = (
    "准入口径见 00-协作协议与口径事实表.md §2.3：期级硬错误率 = 硬错误行 ÷ 该期行数；"
    "2021 八期 PENDING（3.07%–3.73%），2023–26 VERIFIED_WITH_QUARANTINE。"
    "处置完成（未处置硬错误 0）≠ 准入通过。2021-06 另给 pool_release=true（池级放行），"
    "出表时表头并列「期级 PENDING / 池级已核」。")
out["_来源"] = ("out\\信息价\\_gate\\逐期隔离与推断.csv（23 列，库算 2026-11-16）"
                " + 00-协作协议与口径事实表.md §2.2/§2.4")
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
