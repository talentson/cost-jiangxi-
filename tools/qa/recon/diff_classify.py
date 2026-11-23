# -*- coding: utf-8 -*-
"""Phase 1 Task 1 差异分桶：把 Phase 0 的可比差异归到 HIT/ROUNDING/DATA/CALIBER/BUG。

只读模块：定额库 `file:...?mode=ro` 打开，只 SELECT；不写库、不改语料、不装依赖、
不碰 `pricing.py` / `cli.py` / `web` / `reports`。

口径（plan 2026-11-23 Task 1，按顺序**互斥**）：
  1. HIT      : |calc-source| <= 0.01
  2. ROUNDING : |calc-source| <= 0.02（分位取整）
  3. DATA     : qty>0 且 base>0 且 (|diff/qty| / base) <= 0.001
                （源件「有效基价」source/qty 与库内 base 的相对差 ≤0.1%）
  4. CALIBER  : |diff| > max(0.02, |source|*0.001)（换算/不同子目/未计价材）
  5. BUG      : 其余（同口径却不等，必须逐条人工复核）

`calc = base * qty`；`diff = calc - source`；全程 Decimal，无 float。
候选找法与 `baseline_metrics.l1_baseline` 同源：剥「换」、跨库按 (归一单位, 基价) 去重，
源行单位经 `baseline_metrics._base_unit` 归一后必须唯一命中，否则不可比（不进分桶）。

含「换」的行**显式入表**（不静默跳过）：bucket=CALIBER、base/calc/diff=None、
note 固定为「换：未拆换算，Phase 2 按换算规则重算」；`summarize` 单列 `huan`，
不计入 comparable 五桶。故 `total == comparable + huan`，
`comparable == hit + rounding + data + caliber + bug`。
"""
from __future__ import annotations

import argparse
import csv
import os
import sys
from decimal import Decimal

# 仓库根（tools/qa/recon 的上三级）。默认路径一律相对它，避免 CLI 从别的 CWD 启动时找错文件。
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

# 允许 `python tools/qa/recon/diff_classify.py ...` 直接跑（此时 sys.path[0] 是脚本目录）。
if __package__ in (None, ""):  # pragma: no cover - CLI bootstrap
    if _REPO_ROOT not in sys.path:
        sys.path.insert(0, _REPO_ROOT)

from tools.qa.recon.baseline_metrics import (  # noqa: E402
    _base_unit, _dec, _load_rows_ro, _strip_huan,
)
from tools.qa.recon.scan_corpus import scan_book  # noqa: E402
from tools.qa.recon.write_manifest import read_tsv, to_text  # noqa: E402

__all__ = ["BUCKETS", "OUT_COLUMNS", "classify_row", "classify_books",
           "summarize", "main"]

BUCKETS = ("HIT", "ROUNDING", "DATA", "CALIBER", "BUG")
OUT_COLUMNS = ("book_id", "code", "unit", "qty", "base", "calc", "source",
               "diff", "bucket", "note")

_CENT = Decimal("0.01")
_TWO_CENT = Decimal("0.02")
_MILLE = Decimal("0.001")
_ZERO = Decimal("0")

_HUAN_NOTE = "换：未拆换算，Phase 2 按换算规则重算"

_BUCKET_KEYS = {"HIT": "hit", "ROUNDING": "rounding", "DATA": "data",
                "CALIBER": "caliber", "BUG": "bug"}


def _fmt(value) -> str:
    """Decimal → 定点文本（无科学计数法）；None → 空串。"""
    return "" if value is None else format(value, "f")


def _bucket_of(calc, source, qty, diff, base) -> tuple[str, str]:
    """按既定顺序返回 (bucket, 理由)，全程 Decimal 比较。

    DATA 用**相对**基价差：`|diff/qty| / base <= 0.001`。因 `diff = base*qty - source`，
    `|diff/qty| = |base - source/qty|`，即源件有效基价 `source/qty` 与库内 base 的绝对差；
    除以 base 后即相对差。旧口径的「≤2 分/单位」绝对阈值会误伤高基价定额（如 base=3775.60
    的 0.28 元/单位差仅 0.0074%），故改为 ≤0.1% 相对阈值。
    """
    if calc is None or source is None or qty is None or qty <= 0 or diff is None:
        return "BUG", "不可比：qty/base/source 缺失或非正"
    adiff = abs(diff)
    if adiff <= _CENT:
        return "HIT", "|diff|<=0.01"
    if adiff <= _TWO_CENT:
        return "ROUNDING", "|diff|<=0.02 分位取整"
    if base is not None and base > 0 and (adiff / qty) / base <= _MILLE:
        return "DATA", "|diff/qty|/base<=0.001 源件有效基价与库内基价相对差<=0.1%"
    if adiff > max(_TWO_CENT, abs(source) * _MILLE):
        return "CALIBER", "|diff|>max(0.02,|source|*0.001) 换算/不同子目/未计价材"
    return "BUG", "其余：同口径却不等，需人工复核"


# --------------------------------------------------------------------------- 对外接口


def classify_row(row: dict, quota_row: tuple) -> dict:
    """单行分桶。

    `row` = {"code","unit","qty","price","amount"}；
    `quota_row` = (lib, code, unit, base)。
    返回 {"code","unit","qty","base","calc","source","diff","bucket","note"}，
    数值字段为 Decimal 或 None，bucket ∈ BUCKETS；note 带桶理由与关键数值供复核。
    """
    row = row if isinstance(row, dict) else {}
    code = "" if row.get("code") is None else str(row["code"])
    unit = "" if row.get("unit") is None else str(row["unit"])
    qty = _dec(row.get("qty"))
    base = _dec(quota_row[3]) if quota_row and len(quota_row) > 3 else None
    source = _dec(row.get("amount"))
    calc = base * qty if (base is not None and qty is not None) else None
    diff = calc - source if (calc is not None and source is not None) else None

    bucket, reason = _bucket_of(calc, source, qty, diff, base)
    lib = "" if not quota_row or quota_row[0] is None else str(quota_row[0])
    note = "%s; calc=%s source=%s diff=%s qty=%s lib=%s" % (
        reason, _fmt(calc), _fmt(source), _fmt(diff), _fmt(qty), lib)

    return {
        "code": code, "unit": unit, "qty": qty, "base": base,
        "calc": calc, "source": source, "diff": diff,
        "bucket": bucket, "note": note,
    }


def _is_huan(row: dict) -> bool:
    """识别显式入表的「换」行：CALIBER + 三个数值字段 None + 固定 note。"""
    return (row.get("bucket") == "CALIBER" and row.get("base") is None
            and row.get("calc") is None and row.get("diff") is None
            and str(row.get("note", "")).startswith("换："))


def classify_books(books: list[dict], quota_db: str) -> list[dict]:
    """逐本逐行挑出可比行并分桶，每条结果带 `book_id`。

    含「换」的行**不再静默跳过**：显式产出一行 CALIBER（base/calc/diff=None、
    note 固定），由 `summarize` 单列 `huan`，Phase 2 按换算规则重算。

    其余不可比（静默跳过，不进分桶、不算差异）：qty<=0、amount 缺失、
    库内查不到、归一单位不符、跨库同号多 (归一单位,基价) 候选（歧义）。
    候选跨库按 (归一单位, 基价) 去重——同价多库不算歧义。
    """
    db_rows, _err = _load_rows_ro(quota_db, ("库", "编号", "单位", "基价"), "quota")

    # key = 剥换编号 → {(归一单位, 基价): (lib, code, unit, base)}
    lookup: dict[str, dict] = {}
    for lib, no, unit, base in db_rows:
        key = _strip_huan(no)
        b = _dec(base)
        if not key or b is None:
            continue
        cand = (_base_unit(unit), b)
        cands = lookup.setdefault(key, {})
        if cand not in cands:
            cands[cand] = ("" if lib is None else str(lib), key, unit, b)

    results: list[dict] = []
    for book in books or []:
        if not isinstance(book, dict):
            continue
        book_id = book.get("book_id", "")
        for row in (book.get("rows") or []):
            if not isinstance(row, dict):
                continue
            code_s = "" if row.get("code") is None else str(row["code"])
            if "换" in code_s:
                results.append({
                    "book_id": book_id,
                    "code": code_s,
                    "unit": "" if row.get("unit") is None else str(row["unit"]),
                    "qty": _dec(row.get("qty")),
                    "base": None, "calc": None, "diff": None,
                    "source": _dec(row.get("amount")),
                    "bucket": "CALIBER",
                    "note": _HUAN_NOTE,
                })
                continue
            qty = _dec(row.get("qty"))
            if qty is None or qty <= 0:
                continue
            if _dec(row.get("amount")) is None:
                continue

            cands = lookup.get(_strip_huan(code_s))
            if not cands:
                continue
            ukey = _base_unit(row.get("unit"))
            matched = [v for (cu, _cb), v in cands.items() if cu == ukey]
            if len(matched) != 1:  # 0=单位不符，>1=歧义：都不可比
                continue

            item = classify_row(row, matched[0])
            item["book_id"] = book_id
            results.append(item)
    return results


def summarize(rows: list[dict]) -> dict:
    """计数：total/comparable/huan/hit/rounding/data/caliber/bug。

    两条恒等式（由测试钉住）：
      total == comparable + huan
      comparable == hit + rounding + data + caliber + bug
    换行只进 huan，不进 comparable 的 caliber。
    """
    counts = {"total": 0, "comparable": 0, "huan": 0,
              "hit": 0, "rounding": 0, "data": 0, "caliber": 0, "bug": 0}
    for row in rows or []:
        row = row if isinstance(row, dict) else {}
        counts["total"] += 1
        if _is_huan(row):
            counts["huan"] += 1
            continue
        counts["comparable"] += 1
        key = _BUCKET_KEYS.get(row.get("bucket"))
        if key is None:
            raise ValueError("未知 bucket：%r" % (row.get("bucket"),))
        counts[key] += 1
    return counts


# --------------------------------------------------------------------------- CLI


def _resolve(path) -> str:
    """相对路径按仓库根解析（清单里的 path 形如 `_tmp/nas_xlsx\\...`）；绝对路径原样。"""
    p = os.fspath(path)
    return p if os.path.isabs(p) else os.path.join(_REPO_ROOT, p)


def main(argv=None) -> int:
    """读清单 → 逐本扫描 → 分桶 → 落 TSV；打印计数；bug==0 退 0，否则退 1。"""
    parser = argparse.ArgumentParser(description="Phase 1 Task 1 差异分桶（只读）")
    parser.add_argument("--manifest", default=os.path.join(
        _REPO_ROOT, "out", "qa", "recon", "corpus.tsv"), help="语料清单 TSV")
    parser.add_argument("--quota-db", default=os.path.join(
        _REPO_ROOT, "out", "sjms_quota.sqlite"), help="定额库（只读）")
    parser.add_argument("--out", default=os.path.join(
        _REPO_ROOT, "out", "qa", "recon", "phase1_diff.tsv"), help="分桶结果 TSV")
    args = parser.parse_args(argv)

    # 清单只存行数，明细需按 path 重新扫描（scan_corpus 口径，只读）。
    books = []
    for manifest_row in read_tsv(_resolve(args.manifest)):
        book = scan_book(_resolve(manifest_row.get("path")))
        book["book_id"] = manifest_row.get("book_id", "")
        books.append(book)

    classified = classify_books(books, _resolve(args.quota_db))
    summary = summarize(classified)

    out_path = _resolve(args.out)
    parent = os.path.dirname(out_path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(out_path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh, delimiter="\t", lineterminator="\n")
        writer.writerow(OUT_COLUMNS)
        for row in classified:
            writer.writerow([to_text(row.get(col, "")) for col in OUT_COLUMNS])

    print("DIFF_CLASSIFY_OK total=%s comparable=%s huan=%s hit=%s "
          "rounding=%s data=%s caliber=%s bug=%s" % (
              summary["total"], summary["comparable"], summary["huan"],
              summary["hit"], summary["rounding"], summary["data"],
              summary["caliber"], summary["bug"]))
    assert summary["total"] == summary["comparable"] + summary["huan"]
    assert summary["comparable"] == sum(summary[k] for k in (
        "hit", "rounding", "data", "caliber", "bug"))
    return 0 if summary["bug"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
