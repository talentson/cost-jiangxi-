# -*- coding: utf-8 -*-
"""Phase 0 门禁：同一份语料跑两遍，逐字节比对 `corpus.tsv` / `metrics.json` / `excluded.tsv`。

接线（只读流水线）：
    scan_dir → evaluate（审计底稿）+ select（取 20 本）→ 按 book_id 排序 → write_tsv
            → excluded.tsv（被排除书 / 被取代副本）
            → baseline_metrics.run(books, quota_db, derived_db) → metrics.json

确定性口径（brief Step 3 / progress R6）：
  · `write_tsv` 只序列化、不排序；排序由本模块按 `book_id` 完成，`book_id` 含文件 sha256 前 8 位，
    同一份语料恒定 → 两跑的 `corpus.tsv` 逐字节相同。
  · `metrics.json` 用 `ensure_ascii=False, sort_keys=True, indent=2` + 行尾 `\n`；
    `run()` 只返回计数/比率/错误字符串，无时间戳、无 dict 插入顺序依赖。
  · `run_once` 的返回值只放**计数 + 三个产物的 sha256**：不含时间戳、不含绝对路径、
    不含 mtime（mtime 只参与 select 的版本比较，不进任何输出）。
  · 派生库缺 `official_quota_2017` 表时 `official_2017` 返回 0/0/0 不抛（R6），
    本模块不覆盖也不补造任何指标字段。
  · **一本都没选中**（空语料 / 全不可用 / corpus.tsv 零数据行）→ 抛 `EmptyCorpusError`，
    `main` 打印 `PHASE0_GATE=FAIL` + `空语料：未选中任何书`，不落全零假产物（最终评审 Finding 1）。

`--out` 既是两个临时 run 目录的父目录，也是最终产物的落盘目录：两跑比对通过后，
把首跑的 `corpus.tsv` / `metrics.json` / `excluded.tsv` 拷到 `--out`，供 Task 8 报告消费。
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import shutil
import sys
import tempfile

# 仓库根（tools/qa/recon 的上三级）。默认路径一律相对它，避免 CLI 从别的 CWD 启动时找错库。
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

# 允许 `python tools/qa/recon/phase0_gate.py ...` 直接跑（此时 sys.path[0] 是脚本目录，
# 仓库根不在 path 上）；以 `python -m tools.qa.recon.phase0_gate` 导入时不触发。
if __package__ in (None, ""):  # pragma: no cover - CLI bootstrap
    if _REPO_ROOT not in sys.path:
        sys.path.insert(0, _REPO_ROOT)

from tools.qa.recon.baseline_metrics import run  # noqa: E402
from tools.qa.recon.scan_corpus import scan_dir  # noqa: E402
from tools.qa.recon.select_corpus import evaluate, select  # noqa: E402
from tools.qa.recon.write_manifest import write_tsv  # noqa: E402

__all__ = ["EmptyCorpusError", "run_once", "main"]

_LIMIT = 20
_ARTIFACTS = ("corpus.tsv", "metrics.json", "excluded.tsv")
_SHA_CHUNK = 1024 * 1024

# 被排除书审计表（spec §4 rule 5 / §4.2）：16 列 COLUMNS 不可动，另落一张四列表。
_EXCLUDED_COLUMNS = ("book_id", "path", "exclude_reason", "superseded_by")


class EmptyCorpusError(RuntimeError):
    """一本都没选中：空语料或全部不可用，门禁不得放行。"""


def _excluded_rows(evaluated: list[dict]) -> list[dict]:
    """被排除书 + 被取代副本 → 确定性排序的四列行。

    `evaluate()` 给被取代副本写的 `exclude_reason` 是 `"superseded:被 <path> 取代"`，
    而 `superseded` 关系挂在胜者身上（只存 loser path）。这里按 path 反查胜者 book_id，
    把副本的原因规范成 `"superseded"` 并填 `superseded_by`，**每个被排除的 book 只一行**。
    """
    winner_by_loser_path: dict[str, str] = {}
    for item in evaluated:
        if not isinstance(item, dict):
            continue
        winner_id = str(item.get("book_id") or "")
        for loser_path in item.get("superseded") or []:
            winner_by_loser_path[str(loser_path)] = winner_id

    rows: list[dict] = []
    for item in evaluated:
        if not isinstance(item, dict) or item.get("usable"):
            continue
        path = str(item.get("path") or "")
        reason = str(item.get("exclude_reason") or "")
        winner_id = winner_by_loser_path.get(path, "")
        if winner_id or reason.startswith("superseded:"):
            reason = "superseded"
        rows.append({
            "book_id": str(item.get("book_id") or ""),
            "path": path,
            "exclude_reason": reason,
            "superseded_by": winner_id,
        })
    rows.sort(key=lambda r: (r["exclude_reason"], r["book_id"]))
    return rows


def _write_excluded(rows: list[dict], path: str) -> int:
    """写 `excluded.tsv`（UTF-8 无 BOM / `\\t` 分隔 / `\\n` 行尾），返回数据行数。"""
    with open(path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh, delimiter="\t", lineterminator="\n")
        writer.writerow(_EXCLUDED_COLUMNS)
        for row in rows:
            writer.writerow([row[col] for col in _EXCLUDED_COLUMNS])
    return len(rows)

# CLI 默认路径（Task 8 Step 5 只给 --corpus / --out 也能跑）；固定锚在仓库根，不随 CWD 漂。
_DEFAULT_CORPUS = os.path.join(_REPO_ROOT, "_tmp", "nas_xlsx")
_DEFAULT_OUT = os.path.join(_REPO_ROOT, "out", "qa", "recon")
_DEFAULT_QUOTA_DB = os.path.join(_REPO_ROOT, "out", "sjms_quota.sqlite")
_DEFAULT_DERIVED_DB = os.path.join(_REPO_ROOT, "out", "gld_derived.sqlite")


def _sha256_file(path) -> str:
    """文件 sha256（流式）；读不了返回空串，不伪造。"""
    digest = hashlib.sha256()
    try:
        with open(os.fspath(path), "rb") as fh:
            for chunk in iter(lambda: fh.read(_SHA_CHUNK), b""):
                digest.update(chunk)
    except OSError:
        return ""
    return digest.hexdigest()


def _read_bytes(path):
    """读文件字节；缺文件返回 None（与空文件区分，避免「两边都没有」误判 PASS）。"""
    try:
        with open(os.fspath(path), "rb") as fh:
            return fh.read()
    except OSError:
        return None


def run_once(corpus_root: str, out_dir: str, quota_db: str, derived_db: str) -> dict:
    """扫描 → 筛选 → 确定性排序 → 落盘 → 指标；返回只含计数与产物 sha256 的 dict。

    空语料 / 全部不可用 → 抛 `EmptyCorpusError`，绝不写「表头-only + 全零指标」的假 PASS。
    """
    books = scan_dir(corpus_root)
    evaluated = evaluate(books)                       # 审计 excluded.tsv 用（select 内部另评一次）
    selected = select(books, _LIMIT)
    if not selected:
        raise EmptyCorpusError("空语料：未选中任何书")
    # write_tsv 不排序：排序是本职责，按 book_id（含 sha256 前缀）定序，保证两跑一致。
    selected = sorted(selected, key=lambda b: str(b.get("book_id") or ""))

    os.makedirs(out_dir, exist_ok=True)
    corpus_path = os.path.join(out_dir, "corpus.tsv")
    if write_tsv(selected, corpus_path) == 0:         # 数据行数为 0 同样不放行
        raise EmptyCorpusError("空语料：未选中任何书")

    excluded_rows = _excluded_rows(evaluated)
    excluded_path = os.path.join(out_dir, "excluded.tsv")
    _write_excluded(excluded_rows, excluded_path)

    metrics = run(selected, quota_db, derived_db)
    metrics_path = os.path.join(out_dir, "metrics.json")
    with open(metrics_path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(metrics, fh, ensure_ascii=False, sort_keys=True, indent=2)
        fh.write("\n")

    return {
        "books_scanned": len(books),
        "books_selected": len(selected),
        "excluded": len(excluded_rows),
        "rows": sum(len(b.get("rows") or []) for b in selected),
        "corpus_sha256": _sha256_file(corpus_path),
        "metrics_sha256": _sha256_file(metrics_path),
        "excluded_sha256": _sha256_file(excluded_path),
    }


def main(argv=None) -> int:
    """两跑逐字节比对；PASS → 拷产物到 --out 并退出 0，FAIL → 退出 1。"""
    parser = argparse.ArgumentParser(description="Phase 0 门禁：两跑一致（corpus.tsv / metrics.json）")
    parser.add_argument("--corpus", default=_DEFAULT_CORPUS, help="语料根目录")
    parser.add_argument("--out", default=_DEFAULT_OUT, help="产物落盘目录（两个临时 run 目录的父目录）")
    parser.add_argument("--quota-db", default=_DEFAULT_QUOTA_DB, help="定额库（只读）")
    parser.add_argument("--derived-db", default=_DEFAULT_DERIVED_DB, help="派生库（只读）")
    args = parser.parse_args(argv)

    out_dir = os.fspath(args.out)
    run_dirs: list[str] = []
    try:
        # 建目录也必须在保护区内：失败时同样打印 FAIL，Task 8 才能无条件依赖标记。
        os.makedirs(out_dir, exist_ok=True)
        run_dirs.append(tempfile.mkdtemp(prefix="phase0-run-a-", dir=out_dir))
        run_dirs.append(tempfile.mkdtemp(prefix="phase0-run-b-", dir=out_dir))

        results = [
            run_once(args.corpus, d, args.quota_db, args.derived_db)
            for d in run_dirs
        ]

        same = results[0] == results[1]
        if same:
            for name in _ARTIFACTS:
                left = _read_bytes(os.path.join(run_dirs[0], name))
                right = _read_bytes(os.path.join(run_dirs[1], name))
                if left is None or left != right:
                    same = False
                    break

        if not same:
            print("PHASE0_GATE=FAIL")
            return 1

        for name in _ARTIFACTS:
            shutil.copyfile(os.path.join(run_dirs[0], name), os.path.join(out_dir, name))
        print("PHASE0_GATE=PASS")
        return 0
    except EmptyCorpusError as exc:
        print("PHASE0_GATE=FAIL")
        print("FAIL reason: %s" % exc)              # stdout：Task 8 可直接读到原因
        return 1
    except Exception as exc:  # 建目录/建临时目录/跑分/拷产物任一失败 → FAIL 标记
        print("PHASE0_GATE=FAIL")
        print("gate error: %s: %s" % (type(exc).__name__, exc), file=sys.stderr)
        return 1
    finally:
        for d in run_dirs:
            shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
