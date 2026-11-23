# -*- coding: utf-8 -*-
"""Phase 2 Task 1 换算诊断（只读、可复现）：统计表-01 含换算关键字行相对定额库基价的改价。

边界：
  · 只读打开 `out/sjms_quota.sqlite`（quota.基价）与 `out/qa/recon/corpus.tsv`；
  · **不实施任何换算**：`std_conv` / `conv_norm_link` 不可用于本口径（见报告 blocker）；
  · 只写调用方指定的 Markdown 报告，不写任何 sqlite / 引擎 / 库文件。

用法：
    python tools/qa/recon/p2t1_conv_diag.py \
        --corpus out/qa/recon/corpus.tsv \
        --quota-db out/sjms_quota.sqlite \
        --out out/qa/recon/p2t1_conv.md
"""
from __future__ import annotations

import argparse
import os
import sqlite3
import sys
from decimal import Decimal, InvalidOperation

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))
if __package__ in (None, ""):  # pragma: no cover - CLI bootstrap
    if _REPO_ROOT not in sys.path:
        sys.path.insert(0, _REPO_ROOT)

from tools.qa.recon.baseline_metrics import _load_rows_ro, _strip_huan  # noqa: E402
from tools.qa.recon.scan_corpus import scan_book  # noqa: E402
from tools.qa.recon.write_manifest import read_tsv  # noqa: E402

__all__ = ["load_base_prices", "rule_family", "diagnose", "render", "main"]

_HUAN_KEYWORDS = ("换为", "实际厚度", "厚")
_TOL = Decimal("0.01")          # 超过 1 分视为改价（避开浮点/舍入噪声）


def _dec(value):
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, Decimal):
        return value if value.is_finite() else None
    try:
        d = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        return None
    return d if d.is_finite() else None


def load_base_prices(quota_db: str) -> dict[str, set[Decimal]]:
    """只读打开定额库：{剥换编号: 该编号出现过的不同基价集合}。"""
    rows, err = _load_rows_ro(quota_db, ("编号", "基价"), "quota")
    if err:
        raise RuntimeError("读取定额库失败：%s" % err)
    out: dict[str, set[Decimal]] = {}
    for no, base in rows:
        code = _strip_huan(no)
        price = _dec(base)
        if not code or price is None:
            continue
        out.setdefault(code, set()).add(price)
    return out


def rule_family(name: str) -> str:
    """规则家族（诊断口径，不实现换算）：厚度调整优先，其次材料替换，其余其他。"""
    text = str(name or "")
    if "实际厚度" in text or "厚" in text:
        return "厚度调整"
    if "换为" in text:
        return "材料替换"
    return "其他"


def diagnose(manifest_rows: list[dict], base_prices: dict[str, set[Decimal]]) -> dict:
    """扫描语料，产出诊断统计（全部为可复现计数，不猜价、不造换算）。"""
    keyword_rows = []
    compared = []
    missing_base = []
    ambiguous_base = []

    for manifest in (manifest_rows or []):
        if not isinstance(manifest, dict):
            continue
        if str(manifest.get("family") or "") != "取费表族":
            continue
        book_id = str(manifest.get("book_id") or "")
        path = manifest.get("path") or ""
        resolved = path if os.path.isabs(path) else os.path.join(_REPO_ROOT, path)
        book = scan_book(resolved)
        if book.get("errors"):
            continue
        for row in book.get("rows") or []:
            name = str(row.get("name") or "")
            if not any(k in name for k in _HUAN_KEYWORDS):
                continue
            code = _strip_huan(row.get("code"))
            src = _dec(row.get("price"))
            rec = {
                "book_id": book_id,
                "code": code,
                "name": name,
                "section": row.get("section") or "分部分项",
                "price": src,
                "family": rule_family(name),
            }
            keyword_rows.append(rec)
            bases = base_prices.get(code)
            if not bases:
                missing_base.append(rec)
                continue
            if len(bases) > 1:
                ambiguous_base.append(dict(rec, bases=sorted(bases)))
                continue
            base = next(iter(bases))
            diff = None if src is None else src - base
            compared.append(dict(rec, base=base, diff=diff))

    # 真正改价 = 有价且与基价相差 >0.01；同源等于基价或源件无价都不算改价
    changed = [r for r in compared
               if r["diff"] is not None and abs(r["diff"]) > _TOL]
    unchanged = [r for r in compared if r not in changed]

    by_code = {}
    by_family = {}
    for r in changed:
        by_code[r["code"]] = by_code.get(r["code"], 0) + 1
        by_family[r["family"]] = by_family.get(r["family"], 0) + 1

    return {
        "keyword_rows": keyword_rows,
        "changed": changed,
        "unchanged": unchanged,
        "missing_base": missing_base,
        "ambiguous_base": ambiguous_base,
        "by_code": dict(sorted(by_code.items(), key=lambda kv: (-kv[1], kv[0]))),
        "by_family": dict(sorted(by_family.items(), key=lambda kv: (-kv[1], kv[0]))),
    }


def render(diag: dict, *, corpus: str, quota_db: str) -> str:
    changed = diag["changed"]
    families = ("材料替换", "厚度调整", "其他")
    total_kw = len(diag["keyword_rows"])
    examples = sorted(changed, key=lambda r: (r["family"], r["code"], r["book_id"]))[:5]

    lines = [
        "# Phase 2 Task 1 — 换算诊断（只报告，不实现）",
        "",
        "> 统计口径：取费表族表-01 明细行中，`name` 含 `换为` / `实际厚度` / `厚` 且源件"
        " `单价` 相对定额库 `quota.基价` 相差 >0.01 元的行。基价只读自 `%s`。"
        % quota_db,
        "> 语料：`%s`（取费表族）。`None` 价 / 库内无编号 / 同号多价均单列，不猜价、不造换算。"
        % corpus,
        "",
        "## 总览",
        "",
        "| 指标 | 数量 |",
        "|---|---:|",
        "| 含换算关键字的行 | %d |" % total_kw,
        "| 其中：相对库内基价**已改价** | %d |" % len(changed),
        "| 其中：与基价一致（未改价） | %d |" % len(diag["unchanged"]),
        "| 其中：库内无编号（无法比基价） | %d |" % len(diag["missing_base"]),
        "| 其中：同编号多个不同基价（歧义） | %d |" % len(diag["ambiguous_base"]),
        "",
        "## 按规则家族",
        "",
        "| 家族 | 改价行数 |",
        "|---|---:|",
    ]
    for f in families:
        lines.append("| %s | %d |" % (f, diag["by_family"].get(f, 0)))
    lines += [
        "",
        "> 家族判定：含 `实际厚度` / `厚` → 厚度调整（优先）；仅含 `换为` → 材料替换；"
        "其余 → 其他。两者同时出现（如「厚85 换为【C25】」）归厚度调整，"
        "因为价差主因是厚度而非材料本身。此分类仅用于统计，**不代表已实现换算**。",
        "",
        "## 按定额编号（改价行数，降序）",
        "",
        "| code | 改价行数 |",
        "|---|---:|",
    ]
    for code, n in list(diag["by_code"].items())[:20]:
        lines.append("| %s | %d |" % (code, n))
    if len(diag["by_code"]) > 20:
        lines.append("| … | … |")

    lines += ["", "## 5 个示例（改价行）", "",
              "| book_id | code | 家族 | 源件单价 | 库内基价 | 差额 | name |",
              "|---|---|---|---:|---:|---:|---|"]
    for r in examples:
        base = r.get("base")
        diff = r.get("diff")
        lines.append("| %s | %s | %s | %s | %s | %s | %s |" % (
            r["book_id"], r["code"], r["family"],
            _fmt(r.get("price")), _fmt(base), _fmt(diff),
            str(r["name"]).replace("|", "\\|").replace("\n", " ")))
    if not examples:
        lines.append("| （无） | | | | | | |")

    lines += [
        "",
        "## Blocker（为什么现在不实现换算）",
        "",
        "1. **`std_conv` 的可用换算是修缮 2001 口径**：`out/gld.sqlite.std_conv` 的"
        " 记录按 `series`/`book` 分册，其中与修缮相关的是"
        " 「江西2001序列定额 / 全国统一房屋修缮工程预算定额江西省单位估价表(2000)」"
        "（315 行），另有 2004/2017 等册；它们以 `rec_id`/`sid` 为换算记录自增序，"
        "并不直接等同于本语料的定额子目。",
        "2. **`conv_norm_link` 禁止 rec_id 连定额子目**：7366 行全为 `linked='N'`，"
        " reason 明确写「sid/rec_id 是换算记录自增序，非定额子目ID（§24 反例），"
        " 禁止 join norm_item」。因此无法把换算记录可靠挂接到 `B1-4` 等子目并复算单价。",
        "3. **结论**：换算规则**不可实现**，本任务只做诊断计数与归因。"
        " 同一编号 B1-4 在源件出现多个不同单价（厚 85/80/63/30/50/100/65/35 等），"
        " 正是换算未复算的直接证据；待业务方给出可挂接的 2004 换算规则表或"
        " 人工复核的换算后单价后再实现。",
        "",
    ]
    return "\n".join(lines)


def _fmt(value) -> str:
    if value is None:
        return "未取到"
    if isinstance(value, Decimal):
        return format(value, "f")
    return str(value)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Phase 2 Task 1 换算诊断（只读）")
    parser.add_argument("--corpus", default=os.path.join(
        _REPO_ROOT, "out", "qa", "recon", "corpus.tsv"), help="语料清单 TSV")
    parser.add_argument("--quota-db", default=os.path.join(
        _REPO_ROOT, "out", "sjms_quota.sqlite"), help="定额库（只读）")
    parser.add_argument("--out", default=os.path.join(
        _REPO_ROOT, "out", "qa", "recon", "p2t1_conv.md"), help="诊断报告 MD")
    args = parser.parse_args(argv)

    corpus = _resolve(args.corpus)
    quota_db = _resolve(args.quota_db)
    manifest = read_tsv(corpus)
    base_prices = load_base_prices(quota_db)
    diag = diagnose(manifest, base_prices)
    text = render(diag, corpus=args.corpus, quota_db=args.quota_db)
    out_path = _resolve(args.out)
    parent = os.path.dirname(out_path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(out_path, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)
    print("CONV_DIAG_OK keyword_rows=%d changed=%d unchanged=%d "
          "missing_base=%d ambiguous=%d families=%s"
          % (len(diag["keyword_rows"]), len(diag["changed"]),
             len(diag["unchanged"]), len(diag["missing_base"]),
             len(diag["ambiguous_base"]), diag["by_family"]))
    return 0


def _resolve(path) -> str:
    p = os.fspath(path)
    return p if os.path.isabs(p) else os.path.join(_REPO_ROOT, p)


if __name__ == "__main__":
    raise SystemExit(main())
