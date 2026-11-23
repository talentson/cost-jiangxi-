# -*- coding: utf-8 -*-
"""Phase 1 Task 2 — 2004 块级对账 L1 / L2 / L3（只读、不写库、不判引擎对错）。

三层口径：
  · L1：直接复用 `out/qa/recon/phase1_diff.tsv` 的分桶，按 book_id 汇总
        total / comparable / hit / rounding / data / caliber / huan / bug。
  · L2：**先覆盖、后 ±0.01 门禁**。`price_project(..., system_id="jx-2008-2004")`
        的 `fee["A"]` 对比书级 `t04_a`（多块书的 t04_a 已是各块 A 之和，由 scan_corpus 给出）；
        只有行覆盖与金额覆盖都 ≥0.95 才判 `|引擎A − 源件A| <= 0.01`，
        否则记「覆盖不足，不判」——库内无此定额行时引擎 A 结构性偏小，不能算 L2 不通过（假红）。
        Phase 2 Task 1：L2 的引擎 A 与覆盖行**只取 `section=分部分项`**（技术措施如
        垂直运输 8,821.83 不进引擎 A；源件 t04_a 本就不含它）；`build_project(...,
        sections=None)` 保留全量行供显式对账。
  · L3：**差异基线，不作 pass/fail**。引擎 `total()` 对比 `t04_total`，差额拆六个桶：
        价差（其中项，不计入加项和）/ 未计价材 / 措施 / 规费税率 / DATA / BUG。
        `None` 表示「未取到」，**不猜 0**；只有全部加项桶都可测时才要求和 == 差额，
        否则报告「桶不闭合（缺源）」。价差来自表-03，scan_book 未取到 → 记「价差未取到」。

只读边界：定额库由 pricing.py 以 `mode=ro` 打开；本模块只读 TSV / 语料文件，
只写调用方指定的报告 TSV/MD；不改 pricing.py / cli.py / web / reports / Phase 0 模块。
"""
from __future__ import annotations

import argparse
import csv
import os
import sys
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))

# 允许 `python tools/qa/recon/recon_2004.py ...` 直接跑（此时 sys.path[0] 是脚本目录）
if __package__ in (None, ""):  # pragma: no cover - CLI bootstrap
    if _REPO_ROOT not in sys.path:
        sys.path.insert(0, _REPO_ROOT)

from tools.engine.pricing import price_project  # noqa: E402
from tools.model.project import BillItem, Project, QuotaItem, Section, Unit  # noqa: E402
from tools.qa.recon.baseline_metrics import _load_rows_ro, _strip_huan  # noqa: E402
from tools.qa.recon.scan_corpus import scan_book  # noqa: E402
from tools.qa.recon.write_manifest import read_tsv, to_text  # noqa: E402

__all__ = [
    "BUCKET_KEYS", "ADDITIVE_BUCKETS", "L1_KEYS", "OUT_COLUMNS",
    "build_project", "empty_buckets", "bucket_sum", "bucket_closure", "bucket_note",
    "load_l1", "clear_l1_cache", "compare_book", "run", "render", "main",
]

_SYSTEM_ID = "jx-2008-2004"
_SECTION_FENBU = "分部分项"     # L2 默认只比分部分项；技术措施（垂直运输等）不进引擎 A
_CENT = Decimal("0.01")
_ZERO = Decimal("0")
_ONE = Decimal("1")
_MIN_COVERAGE = Decimal("0.95")     # 行覆盖 / 金额覆盖双门禁；不足则不判 L2

BUCKET_KEYS = ("价差", "未计价材", "措施", "规费税率", "DATA", "BUG")
ADDITIVE_BUCKETS = BUCKET_KEYS[1:]          # 价差是「其中」项，永不加进桶和
L1_KEYS = ("l1_total", "l1_comparable", "l1_hit", "l1_rounding", "l1_data",
           "l1_caliber", "l1_huan", "l1_bug")
OUT_COLUMNS = (
    "book_id", "family", "profession",
    *L1_KEYS,
    "l2_engine", "l2_source", "l2_diff", "l2_pass",
    "l2_rows_total", "l2_rows_priced", "l2_row_coverage",
    "l2_amount_coverage", "l2_verdict",
    "l3_engine", "l3_source", "l3_diff",
    "bucket_价差", "bucket_未计价材", "bucket_措施", "bucket_规费税率",
    "bucket_DATA", "bucket_BUG", "bucket_note", "error",
)

_L1_BUCKET_KEY = {
    "HIT": "l1_hit", "ROUNDING": "l1_rounding", "DATA": "l1_data",
    "CALIBER": "l1_caliber", "BUG": "l1_bug",
}
_HUAN_PREFIX = "换："

# 清单里 profession_block 是短名（建筑/装饰/安装/市政），引擎映射表用全名
_ENGINE_PROFESSION = {
    "建筑": "建筑工程", "装饰": "装饰工程", "安装": "安装工程",
    "市政": "市政建筑工程", "园林": "园林绿化工程",
}

_L1_PATH = os.path.join(_REPO_ROOT, "out", "qa", "recon", "phase1_diff.tsv")
_L1_CACHE: dict[str, dict[str, dict]] = {}
_QUOTA_CODES_CACHE: dict[str, set[str]] = {}


def _resolve(path) -> str:
    """相对路径按仓库根解析（清单里的 path 形如 `_tmp/nas_xlsx\\...`）。"""
    p = os.fspath(path)
    return p if os.path.isabs(p) else os.path.join(_REPO_ROOT, p)


def _dec(value):
    """宽容转 Decimal：空 / 非法 / 非有限值 → None（不猜 0）。"""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, Decimal):
        return value if value.is_finite() else None
    try:
        d = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        return None
    return d if d.is_finite() else None


def _fmt(value) -> str:
    """渲染值：None → 未取到；金额定点；布尔 → 是/否。"""
    if value is None:
        return "未取到"
    if isinstance(value, bool):
        return "是" if value else "否"
    if isinstance(value, Decimal):
        return format(value, "f")
    return str(value)


def _fmt_ratio(value) -> str:
    """覆盖率 → 一位小数百分比；None → 未取到。"""
    if value is None:
        return "未取到"
    return "%s%%" % (value * 100).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


def _quota_codes(quota_db: str | None) -> set[str]:
    """定额库内可解析基价的编号集合（剥「换」），与 diff_classify 候选规则同源。

    只读打开 db；缺库 / 缺表 → 空集合（覆盖判 0，不伪造命中）。
    """
    path = os.path.abspath(_resolve(
        quota_db or os.path.join(_REPO_ROOT, "out", "sjms_quota.sqlite")))
    if path in _QUOTA_CODES_CACHE:
        return _QUOTA_CODES_CACHE[path]
    codes: set[str] = set()
    if os.path.exists(path):
        rows, _err = _load_rows_ro(path, ("编号", "基价"), "quota")
        for no, base in rows:
            if _dec(base) is None:               # 基价不可解析 → 无可用候选（同 diff_classify）
                continue
            code = _strip_huan(no)
            if code:
                codes.add(code)
    _QUOTA_CODES_CACHE[path] = codes
    return codes


# ---------------------------------------------------------------- 模型 / L1
def _rows_for_sections(book: dict | None, sections) -> list[dict]:
    """按 section 过滤源件明细行。

    默认 `sections=("分部分项",)` —— L2 只比分部分项，技术措施（垂直运输/脚手架/
    模板/超高/大型机械/施工排水/降水）不进引擎 A。`sections=None` 表示全部行
    （保留旧行为，供显式全量对账）。缺 `section` 字段的旧夹具按分部分项处理。
    """
    allowed = None if sections is None else set(sections)
    rows = []
    for row in ((book or {}).get("rows") or []):
        if not isinstance(row, dict):
            continue
        section = row.get("section") or _SECTION_FENBU
        if allowed is not None and section not in allowed:
            continue
        rows.append(row)
    return rows


def build_project(book: dict, profession: str, *, sections=(_SECTION_FENBU,)) -> Project:
    """把 scan_book 的 rows 转成一颗最小 Project。

    只从源件取 `code` → `QuotaItem.no`、`qty` → `QuotaItem.qty`（Decimal）；
    price / amount / name / unit 一律惰性占位（引擎从定额库重新取价，不消费它们），
    **绝不把源件金额或推算金额喂给引擎**。缺数量按 0（与引擎 `_num(None)` 一致）。
    `profession` 仅用于接口对称，本函数不据此编造任何数据。
    `sections` 默认只纳入分部分项行（L2 口径）；传 `None` 纳入全部行。
    """
    quotas = []
    for row in _rows_for_sections(book, sections):
        qty = _dec(row.get("qty"))
        quotas.append(QuotaItem(
            no="" if row.get("code") is None else str(row["code"]),
            name="" if row.get("name") is None else str(row["name"]),
            unit="" if row.get("unit") is None else str(row["unit"]),
            qty=_ZERO if qty is None else qty,
            price=_ZERO,
            amount=_ZERO,
        ))
    bill = BillItem(code="BOOK", name="", feature="", unit="", qty=_ONE,
                    price=_ZERO, amount=_ZERO, quotas=quotas)
    section = Section(name="BOOK", bills=[bill])
    unit = Unit(name="BOOK", sections=[section])
    return Project(name=str((book or {}).get("book_id") or "BOOK"), units=[unit])


def clear_l1_cache() -> None:
    """清空 L1 清单缓存（切换 phase1_diff.tsv 路径时调用）。"""
    _L1_CACHE.clear()


def load_l1(path: str | None = None) -> dict[str, dict]:
    """读 phase1_diff.tsv → `{book_id: {l1_* 计数}}`（同一路径只读一次）。

    换行行（bucket=CALIBER 且 note 以「换：」开头）单列 huan，不进 comparable 五桶，
    与 diff_classify.summarize 的恒等式一致：total == comparable + huan。
    """
    resolved = _resolve(path or _L1_PATH)
    if resolved in _L1_CACHE:
        return _L1_CACHE[resolved]
    counts: dict[str, dict] = {}
    if os.path.exists(resolved):
        for raw in read_tsv(resolved):
            book_id = str(raw.get("book_id") or "")
            if not book_id:
                continue
            item = counts.setdefault(book_id, {k: 0 for k in L1_KEYS})
            item["l1_total"] += 1
            bucket = str(raw.get("bucket") or "").strip().upper()
            note = str(raw.get("note") or "")
            if bucket == "CALIBER" and note.startswith(_HUAN_PREFIX):
                item["l1_huan"] += 1
                continue
            item["l1_comparable"] += 1
            key = _L1_BUCKET_KEY.get(bucket)
            if key is None:
                raise ValueError("未知 L1 bucket：%r（book_id=%s）" % (bucket, book_id))
            item[key] += 1
    _L1_CACHE[resolved] = counts
    return counts


# ---------------------------------------------------------------- L3 桶（纯函数）
def empty_buckets() -> dict[str, Decimal | None]:
    """全未取到的桶（None = 未取到，不是 0）。"""
    return {key: None for key in BUCKET_KEYS}


def bucket_sum(buckets: dict | None) -> Decimal | None:
    """加项桶和；任一加项未取到 → None。价差（其中项）永不计入。"""
    values = []
    for key in ADDITIVE_BUCKETS:
        value = _dec((buckets or {}).get(key))
        if value is None:
            return None
        values.append(value)
    return sum(values, _ZERO)


def bucket_closure(buckets: dict | None, diff) -> tuple[bool, str]:
    """桶和是否等于 L3 差额。返回 (是否闭合, 说明)。"""
    total = bucket_sum(buckets)
    if total is None:
        return False, "桶不闭合（缺源）"
    expected = _dec(diff)
    if expected is None:
        return False, "桶不闭合（L3 差异未取到）"
    if total == expected:
        return True, "闭合"
    return (False, "桶不闭合（桶和 %s ≠ 差异 %s，差 %s）"
            % (_fmt(total), _fmt(expected), _fmt(total - expected)))


def bucket_note(buckets: dict | None, diff=None) -> str:
    """一句口径说明：价差未取到 + 闭合判定。"""
    parts = []
    if _dec((buckets or {}).get("价差")) is None:
        parts.append("价差未取到")
    parts.append(bucket_closure(buckets, diff)[1])
    return "；".join(parts)


# ---------------------------------------------------------------- 单本对账
def compare_book(book: dict, profession: str, *, l1_counts: dict | None = None,
                 quota_db: str | None = None,
                 quota_codes: set[str] | None = None) -> dict:
    """一本书的 L1/L2/L3 结果；引擎抛错只记 error，L2/L3 留 None，不中断。

    L2 先算覆盖再判门禁：`quota_codes`（默认从定额库只读加载）给出哪些源件编号
    在库内有可用候选；行覆盖或金额覆盖 <0.95 记「覆盖不足，不判」，不算假红。
    L2 的引擎 A 与覆盖行均只取 `section=分部分项`（技术措施不进 A）。
    """
    book = book if isinstance(book, dict) else {}
    counts = l1_counts if l1_counts is not None else load_l1()
    book_id = str(book.get("book_id") or "")
    l1 = dict(counts.get(book_id) or {})
    for key in L1_KEYS:
        l1.setdefault(key, 0)

    row = {
        "book_id": book_id,
        "family": str(book.get("family") or ""),
        "profession": str(book.get("profession") or profession or ""),
        **{key: int(l1[key]) for key in L1_KEYS},
        "l2_engine": None, "l2_source": None, "l2_diff": None, "l2_pass": None,
        "l2_rows_total": 0, "l2_rows_priced": 0, "l2_row_coverage": None,
        "l2_amount_coverage": None, "l2_verdict": "未取到",
        "l3_engine": None, "l3_source": None, "l3_diff": None,
        "buckets": empty_buckets(),
        "bucket_note": bucket_note(empty_buckets(), None),
        "error": "",
    }

    try:
        engine_profession = _ENGINE_PROFESSION.get(
            str(profession or book.get("profession") or "").strip(),
            str(profession or book.get("profession") or "").strip())
        result = price_project(
            build_project(book, profession),
            system_id=_SYSTEM_ID,
            profession=engine_profession,
            db_path=quota_db,
        )
        engine_a = _dec(result.fee.get("A"))
        engine_total = _dec(result.total())
        source_a = _dec(book.get("t04_a"))
        source_total = _dec(book.get("t04_total"))

        # 覆盖先行：库内无候选的行引擎取不到价，A 会结构性偏小，不能据此判 L2 不通过。
        # Phase 2 Task 1：覆盖行与引擎 A 同样只取分部分项，技术措施不进 L2。
        codes = quota_codes if quota_codes is not None else _quota_codes(quota_db)
        comparable_codes = []
        for source_row in _rows_for_sections(book, (_SECTION_FENBU,)):
            code = "" if source_row.get("code") is None else str(source_row["code"]).strip()
            if not code or _dec(source_row.get("amount")) is None:
                continue
            comparable_codes.append(code)
        rows_total = len(comparable_codes)
        rows_priced = sum(1 for code in comparable_codes if _strip_huan(code) in codes)
        row_cov = (Decimal(rows_priced) / Decimal(rows_total)) if rows_total else None
        amount_cov = (engine_a / source_a if source_a is not None and source_a > 0
                      and engine_a is not None else None)

        row["l2_rows_total"] = rows_total
        row["l2_rows_priced"] = rows_priced
        row["l2_row_coverage"] = row_cov
        row["l2_amount_coverage"] = amount_cov
        row["l2_engine"] = engine_a
        row["l2_source"] = source_a
        if engine_a is not None and source_a is not None:
            diff = engine_a - source_a
            row["l2_diff"] = diff
            row["l2_pass"] = abs(diff) <= _CENT

        if engine_a is None or source_a is None:
            verdict = "未取到"
        elif (row_cov is None or row_cov < _MIN_COVERAGE
              or amount_cov is None or amount_cov < _MIN_COVERAGE):
            verdict = "覆盖不足，不判"
        else:
            verdict = "通过" if abs(row["l2_diff"]) <= _CENT else "不通过"
        row["l2_verdict"] = verdict

        row["l3_engine"] = engine_total
        row["l3_source"] = source_total
        if engine_total is not None and source_total is not None:
            row["l3_diff"] = engine_total - source_total

        # scan_book 不产价差/未计价材/措施/规费税率/DATA/BUG 的金额，一律留 None；
        # 只有调用方显式给出可追溯来源的价差（非 scan_book 字段）才填，绝不猜 0。
        buckets = empty_buckets()
        if book.get("t04_price_diff") is not None:
            buckets["价差"] = _dec(book.get("t04_price_diff"))
        row["buckets"] = buckets
        row["bucket_note"] = bucket_note(buckets, row["l3_diff"])
    except Exception as exc:  # unmapped profession / mixed system / 费率缺源 …
        row["error"] = "%s: %s" % (type(exc).__name__, exc)
    return row


# ---------------------------------------------------------------- 语料批次
def run(manifest_rows: list[dict], quota_db: str) -> list[dict]:
    """按清单顺序逐本扫描 + 对账；单本失败由 compare_book 收进 error，不中断。"""
    l1 = load_l1()
    rows = []
    for manifest in (manifest_rows or []):
        if not isinstance(manifest, dict):
            continue
        book = scan_book(_resolve(manifest.get("path") or ""))
        book["book_id"] = str(manifest.get("book_id") or "")
        book["family"] = manifest.get("family") or book.get("family")
        book["profession"] = (manifest.get("profession_block")
                              or manifest.get("profession") or book.get("profession"))
        for key in ("t04_a", "t04_total"):
            value = _dec(manifest.get(key))
            if value is not None:                 # 清单值优先；缺则回落扫描值
                book[key] = value
        rows.append(compare_book(book, book["profession"], l1_counts=l1,
                                 quota_db=quota_db))
    return rows


# ---------------------------------------------------------------- 报告
def render(rows: list[dict]) -> str:
    """Markdown 报告，固定四节：## L1 / ## L2 / ## L3 / ## 差异桶。"""
    lines = [
        "# 2004 L1/L2/L3 块级对账",
        "",
        "> 口径：**L2 先覆盖后判**：行覆盖与金额覆盖均 ≥0.95 才用 ±0.01 门禁"
        "（|引擎 A − 源件 t04_a| ≤ 0.01）；覆盖不足记「不判」，避免把库内无编号造成的"
        "结构性偏小误报为不通过。**L3 只作差异基线，不判引擎对错**。",
        "> 价差是「其中」项，不计入加项桶和；加项桶和仅在全部加项可测时才要求闭合。",
        "> 价差来自表-03，scan_book 未取到 → 记「价差未取到」，不猜 0。",
        "> 多块书的 t04_a 已是各块 A 之和（scan_corpus 口径）；L1 复用 phase1_diff.tsv 分桶。",
        "> L2 只比分部分项行（章标题/措施关键字分段）：垂直运输/脚手架等技术措施不进引擎 A，"
        "源件 t04_a 亦不含它们；全量口径需显式 `build_project(..., sections=None)`。",
        "",
    ]

    data = [r if isinstance(r, dict) else {} for r in (rows or [])]

    lines += ["## L1", ""]
    lines.append("| book_id | family | profession | total | comparable | hit | rounding | data | caliber | huan | bug |")
    lines.append("|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for r in data:
        lines.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            _fmt(r.get("book_id")), _fmt(r.get("family")), _fmt(r.get("profession")),
            *[_fmt(r.get(k)) for k in L1_KEYS]))
    lines.append("")

    lines += ["## L2", ""]
    lines.append("| book_id | 引擎 A | 源件 t04_a | 差额 | 已价行/总行 | 行覆盖 | 金额覆盖 | 判定 | ±0.01 | error |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---|---|")
    for r in data:
        lines.append("| %s | %s | %s | %s | %s/%s | %s | %s | %s | %s | %s |" % (
            _fmt(r.get("book_id")), _fmt(r.get("l2_engine")), _fmt(r.get("l2_source")),
            _fmt(r.get("l2_diff")),
            _fmt(r.get("l2_rows_priced")), _fmt(r.get("l2_rows_total")),
            _fmt_ratio(r.get("l2_row_coverage")),
            _fmt_ratio(r.get("l2_amount_coverage")),
            _fmt(r.get("l2_verdict")), _fmt(r.get("l2_pass")),
            _fmt(r.get("error") or "无")))
    l2_pass = sum(1 for r in data if r.get("l2_verdict") == "通过")
    l2_fail = sum(1 for r in data if r.get("l2_verdict") == "不通过")
    l2_low = sum(1 for r in data if r.get("l2_verdict") == "覆盖不足，不判")
    l2_missing = sum(1 for r in data if r.get("l2_verdict") == "未取到")
    lines += ["", "可判 %d 本：通过 %d / 不通过 %d；覆盖不足 %d 本（不计入分母）。未取到 %d 本。"
              % (l2_pass + l2_fail, l2_pass, l2_fail, l2_low, l2_missing), ""]

    lines += ["## L3", ""]
    lines.append("| book_id | 引擎总造价 | 源件 t04_total | 差额 | error |")
    lines.append("|---|---:|---:|---:|---|")
    for r in data:
        lines.append("| %s | %s | %s | %s | %s |" % (
            _fmt(r.get("book_id")), _fmt(r.get("l3_engine")), _fmt(r.get("l3_source")),
            _fmt(r.get("l3_diff")), _fmt(r.get("error") or "无")))
    l3_cmp = sum(1 for r in data if r.get("l3_diff") is not None)
    lines += ["", "L3 差异基线可测 **%d/%d** 本；仅列差异，不据此判引擎对错。"
              % (l3_cmp, len(data)),
              "L3 **不是 pass/fail 门禁**：价差/未计价材/措施不在 scan_book 中，故 buckets 多为 `None`（未取到）。", ""]

    lines += ["## 差异桶", ""]
    lines.append("| book_id | 价差(其中) | 未计价材 | 措施 | 规费税率 | DATA | BUG | 加项和 | 闭合说明 |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---|")
    for r in data:
        buckets = r.get("buckets") or empty_buckets()
        lines.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            _fmt(r.get("book_id")),
            *[_fmt(buckets.get(k)) for k in BUCKET_KEYS],
            _fmt(bucket_sum(buckets)), _fmt(r.get("bucket_note"))))
    lines += ["", "加项和 = 未计价材 + 措施 + 规费税率 + DATA + BUG；价差是「其中」项，不得计入。"
              "未取到的桶记「未取到」，桶和亦记「未取到」，不作 0 处理。", ""]
    return "\n".join(lines)


# ---------------------------------------------------------------- CLI
def main(argv=None) -> int:
    global _L1_PATH
    parser = argparse.ArgumentParser(description="Phase 1 Task 2 — 2004 L1/L2/L3 块级对账（只读）")
    parser.add_argument("--manifest", default=os.path.join(
        _REPO_ROOT, "out", "qa", "recon", "corpus.tsv"), help="语料清单 TSV")
    parser.add_argument("--out", default=os.path.join(
        _REPO_ROOT, "out", "qa", "recon", "phase1_2004.md"), help="报告 MD（同目录另落 TSV）")
    parser.add_argument("--quota-db", default=os.path.join(
        _REPO_ROOT, "out", "sjms_quota.sqlite"), help="定额库（只读）")
    parser.add_argument("--diff", default=_L1_PATH, help="L1 分桶 TSV（phase1_diff.tsv）")
    args = parser.parse_args(argv)

    _L1_PATH = _resolve(args.diff)
    clear_l1_cache()

    manifest = read_tsv(_resolve(args.manifest))
    rows = run(manifest, _resolve(args.quota_db))

    out_path = _resolve(args.out)
    parent = os.path.dirname(out_path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    text = render(rows)
    with open(out_path, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)

    tsv_path = os.path.splitext(out_path)[0] + ".tsv"
    with open(tsv_path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh, delimiter="\t", lineterminator="\n")
        writer.writerow(OUT_COLUMNS)
        for r in rows:
            values = []
            for col in OUT_COLUMNS:
                if col.startswith("bucket_") and col != "bucket_note":
                    values.append(to_text((r.get("buckets") or {}).get(col[len("bucket_"):])))
                else:
                    values.append(to_text(r.get(col)))
            writer.writerow(values)

    l2_pass = sum(1 for r in rows if r.get("l2_verdict") == "通过")
    l2_fail = sum(1 for r in rows if r.get("l2_verdict") == "不通过")
    l2_low = sum(1 for r in rows if r.get("l2_verdict") == "覆盖不足，不判")
    l2_missing = sum(1 for r in rows if r.get("l2_verdict") == "未取到")
    l3_cmp = sum(1 for r in rows if r.get("l3_diff") is not None)
    errors = sum(1 for r in rows if r.get("error"))
    print("RECON_2004_OK books=%d l2_judgeable=%d l2_pass=%d l2_fail=%d "
          "l2_low_coverage=%d l2_missing=%d l3_covered=%d/%d errors=%d"
          % (len(rows), l2_pass + l2_fail, l2_pass, l2_fail, l2_low,
             l2_missing, l3_cmp, len(rows), errors))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
