# -*- coding: utf-8 -*-
"""跨组金额配对扫描器（门禁）。

只抓「同一配对单元里把不同口径的 A / 人工 / 总价配在一起」；正常的分组并列
（用「与」「；」分隔）与否定句不误报。规则与锚来自 T-20261123-001。

用法：
    python tools/qa/caliber_pair_scan.py
    python tools/qa/caliber_pair_scan.py --root tests --root docs --root tools
退出码：0=干净，1=有命中，2=用法错误。
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ANCHORS = {
    "base_a": "5246.48",
    "base_labor": "744.48",
    "base_total": "6938.11",
    "labor_a": "6529.52",
    "labor_labor": "2027.52",
    "labor_total": "8634.87",
}

FORBIDDEN = [
    ("base_a", "labor_total", "库内基价 A 不得与接人工后总价同组"),
    ("base_a", "labor_labor", "库内基价 A 不得与接人工后人工同组"),
    ("labor_a", "base_labor", "接人工后 A 不得与库内基价人工同组"),
    ("labor_a", "base_total", "接人工后 A 不得与库内基价总价同组"),
]

FIELD_HINTS = ("A=", "total=", "总价=", "labor=", "人工=")
NEGATIVE_HINTS = ("不同行", "不得", "不是同一对", "不可", "禁止", "旧缺陷", "残留", "被写成同一对")
SPLIT_RE = re.compile(r"与|；|;|\|")
TEXT_SUFFIXES = {".py", ".md", ".txt", ".json"}
SKIP_PARTS = {"out", "_tmp", "samples", ".git", ".superpowers", ".arts", "tmp_dl", "__pycache__"}
DEFAULT_ROOTS = ("tests", "docs", "tools", "*.md")
WHITELIST = {
    "tests/test_export_pack_pair_cleanup.py",
    "tests/test_caliber_pair_scan.py",
    "tools/qa/caliber_pair_scan.py",
}


def _norm(text: str) -> str:
    return text.replace(",", "")


def scan_text(text: str, *, where: str = "mem") -> list[dict]:
    """逐行、逐配对单元扫描；返回命中列表（不再抛异常）。"""
    hits: list[dict] = []
    for lineno, line in enumerate(text.splitlines(), 1):
        if any(hint in line for hint in NEGATIVE_HINTS):
            continue
        for chunk in SPLIT_RE.split(line):
            flat = _norm(chunk)
            if not any(hint in flat for hint in FIELD_HINTS):
                continue
            for left, right, reason in FORBIDDEN:
                if ANCHORS[left] in flat and ANCHORS[right] in flat:
                    hits.append({
                        "where": where,
                        "line": lineno,
                        "first": ANCHORS[left],
                        "second": ANCHORS[right],
                        "reason": reason,
                        "text": line.strip()[:160],
                    })
    return hits


def _expand(roots) -> list[Path]:
    files: list[Path] = []
    for root in roots:
        path = Path(root)
        if path.is_file():
            files.append(path)
            continue
        if path.is_dir():
            files.extend(p for p in path.rglob("*") if p.is_file())
            continue
        files.extend(Path(".").glob(str(root)))
    return files


def _relative(path: Path) -> str:
    try:
        return path.resolve().relative_to(Path(".").resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def scan_paths(roots, *, skip_products: bool = True) -> list[dict]:
    """扫描文件/目录/glob；默认跳过产物目录与哨兵文件。"""
    hits: list[dict] = []
    for path in _expand(roots):
        rel = _relative(path)
        if rel in WHITELIST:
            continue
        if skip_products and (SKIP_PARTS & set(path.parts)):
            continue
        if path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        hits.extend(scan_text(text, where=rel))
    return hits


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="扫描跨组金额配对残留")
    parser.add_argument("--root", action="append", default=None,
                        help="扫描根（文件/目录/glob，可多次；默认 tests docs tools *.md）")
    args = parser.parse_args(argv)
    hits = scan_paths(args.root or DEFAULT_ROOTS, skip_products=args.root is None)
    if hits:
        for hit in hits:
            print("%s:%d [%s+%s] %s | %s"
                  % (hit["where"], hit["line"], hit["first"], hit["second"],
                     hit["reason"], hit["text"]))
        print("CALIBER_PAIR_SCAN=FAIL hits=%d" % len(hits))
        return 1
    print("CALIBER_PAIR_SCAN=PASS")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())