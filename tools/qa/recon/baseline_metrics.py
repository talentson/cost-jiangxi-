# -*- coding: utf-8 -*-
"""Phase 0 基线指标 M1 / M2 / M3（只读库，只测不改）。

M1 `coverage`      : 定额**行**在 `sjms_quota.quota` 的库内命中比例（按行计，重复号重复计）。
M2 `official_2017` : `gld_derived.official_quota_2017` 的 parse_ok / 名称+单位校验覆盖。
M3 `l1_baseline`   : spec §5.4「覆盖内」L1 金额基线（comparable 行的 ±0.01 命中率）。

口径要点（Fix round 1 已按 review 纠正）：
  · 库一律 `file:...?mode=ro` 打开，只 SELECT；文件不存在 → `error="缺库：..."` + 0 计数；
    其余 sqlite3.Error（锁 / 损坏 / 权限）→ RuntimeError（不可读要报原因，不能当 0）。
  · 编号剥「换」：`re.sub(r"换.*$", "", code)`；单位归一 import `_unit_key`，
    并用 `_base_unit` 先剥源件定额单位的前置倍数（`100m2→m2`）；
    金额全程 `Decimal(str(v))`，无 float；`base × qty` 不变（倍数已含在 qty）。
  · M1：total/hit/miss **按行**（含重复号）；by_lib 仍按**不同编号**（每库各记 1）。
  · M3：`miss` 仅「库内查不到」；换 / 单位不符 / 缺数量 / 缺金额 / 歧义分别进
    `not_comparable`；恒等式 `total == comparable + miss + sum(not_comparable)`。
"""
from __future__ import annotations

import os
import re
import sqlite3
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from tools.engine.pricing import _unit_key

__all__ = ["coverage", "official_2017", "l1_baseline", "run"]

_HUAN = re.compile(r"换.*$")
# 源件定额单位的前置倍数：100m2 / 10m3 / 1000m3 / 12.5m2 / "100 m2"
_UNIT_MULTIPLIER = re.compile(r"^\s*\d+(?:\.\d+)?\s*")
_CENT = Decimal("0.01")
_ONE = Decimal("1")
_HUNDRED = Decimal("100")
_TENTH = Decimal("0.1")
_ZERO_RESULT = {"total": 0, "parse_ok": 0, "verified": 0}
_NOT_COMPARABLE_KEYS = ("huan", "unit_mismatch", "no_qty", "no_amount", "ambiguous")


# --------------------------------------------------------------------------- 基础设施


def _ro_uri(path) -> str:
    """只读 URI（与 pricing.py 一致，Windows 反斜杠转正斜杠）。"""
    return "file:%s?mode=ro" % str(path).replace("\\", "/")


def _connect_ro(path):
    """打开只读连接，返回 (conn|None, error)。

    - 文件不存在 → (None, "缺库：<path>")，调用方按缺源记 0 并在 error 留痕；
    - 其余 sqlite3.Error → RuntimeError（缺库以外不可当 0，必须带原始原因）。
    """
    if not os.path.exists(str(path)):
        return None, "缺库：%s" % path
    try:
        return sqlite3.connect(_ro_uri(path), uri=True), ""
    except sqlite3.Error as e:
        raise RuntimeError("只读打开失败：%s（%s）" % (path, e)) from e


def _table_exists(con: sqlite3.Connection, name: str) -> bool:
    return con.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone() is not None


def _load_rows_ro(db_path: str, columns: tuple, table: str):
    """唯一的「只读打开 + 按列名 SELECT」入口（coverage / official_2017 / l1 共用）。

    返回 (rows, error)：缺库 → ([], "缺库：...")；缺表 → ([], "")；
    其余 sqlite3.Error（锁 / 损坏 / 列不对）→ RuntimeError，绝不静默当 0。
    """
    con, err = _connect_ro(db_path)
    if con is None:
        return [], err
    try:
        if not _table_exists(con, table):
            return [], ""
        return con.execute(
            "SELECT %s FROM %s" % (", ".join(columns), table)
        ).fetchall(), ""
    except sqlite3.Error as e:
        raise RuntimeError("只读读取失败：%s（%s）" % (db_path, e)) from e
    finally:
        con.close()


def _strip_huan(code) -> str:
    """剥「换」后缀并去空白：`A1-1换C30` → `A1-1`；无「换」原样。"""
    return _HUAN.sub("", str(code or "")).strip()


def _base_unit(unit) -> str:
    """剥源件定额单位的前置倍数后归一：`100m2→m2`、`10m3→m3`、`100m²→m2`、`m2→m2`。

    为什么：源件行单位写的是**定额单位**（`100m2` / `10m3` / `1000m3`），数量 qty 已是
    该定额单位量；`quota.单位` 却是**基单位**，倍数单列在 `quota.单位系数`。
    金额比 `基价 × qty` 本就闭合（倍数已含在 qty 里），L1 单位门禁只需比基单位。

    只剥**最前面**一个整数/小数 + 空白；本语料无「真实单位 token 自带前导数字」的情形，
    故不做更细的词法判定（如 `m2` 里的 `2` 不在串首，不会被剥）。
    """
    return _unit_key(_UNIT_MULTIPLIER.sub("", str(unit or ""), count=1))


def _dec(v):
    """宽容转 Decimal：同时吃 str / Decimal / int；空、非法、非有限值返回 None。"""
    if v is None or isinstance(v, bool):
        return None
    s = str(v).strip()
    if not s:
        return None
    try:
        d = Decimal(s)
    except (InvalidOperation, ValueError):
        return None
    return d if d.is_finite() else None


def _is_one(v) -> bool:
    """parse_ok 判 1：兼容 1 / "1" / 1.0 / True / "true"。"""
    if isinstance(v, bool):
        return v
    if v is None:
        return False
    try:
        return Decimal(str(v).strip()) == _ONE
    except (InvalidOperation, ValueError):
        return str(v).strip().lower() in ("true", "yes")


def _nonblank(v) -> bool:
    return v is not None and str(v).strip() != ""


# --------------------------------------------------------------------------- M1


def coverage(codes: list[str], quota_db: str) -> dict:
    """M1：定额**行**（剥「换」后非空）在 `quota` 任一库命中的比例。

    - `total` = 非空剥换编号的个数（**按行，重复号重复计**）；
      `hit` = 其中任一库命中的行数；`miss` = total - hit。
    - `by_lib` = 每个库命中的**不同编号数**（同号落多库则各库各记 1），按库名排序。
    - `error` = "" 或 "缺库：<path>"（缺库时 0 计数 + 留痕，不抛）。
    """
    stripped = [s for s in (_strip_huan(c) for c in (codes or [])) if s]
    total = len(stripped)
    db_rows, err = _load_rows_ro(quota_db, ("库", "编号"), "quota")
    if err:
        return {"total": total, "hit": 0, "miss": total, "by_lib": {}, "error": err}

    code_libs: dict[str, set] = {}
    for lib, no in db_rows:
        key = _strip_huan(no)
        if key:
            code_libs.setdefault(key, set()).add(lib if lib is not None else "")

    hit = sum(1 for s in stripped if s in code_libs)            # 按行，含重复号
    by_lib: dict[str, int] = {}
    for code in set(stripped) & set(code_libs):                  # 按不同编号
        for lib in code_libs[code]:
            by_lib[lib] = by_lib.get(lib, 0) + 1
    by_lib = {k: by_lib[k] for k in sorted(by_lib)}

    return {"total": total, "hit": hit, "miss": total - hit,
            "by_lib": by_lib, "error": ""}


# --------------------------------------------------------------------------- M2


def official_2017(derived_db: str) -> dict:
    """M2：official_quota_2017 的 parse_ok / 名称+单位校验覆盖。

    - `total` = 表行数；`parse_ok` = parse_ok=1 行数；
      `verified` = parse_ok=1 且 name、unit 都非空的行数。
    - 表不存在 / 库文件不存在 → 0/0/0，不抛；其余不可读 → RuntimeError。
    """
    rows, _err = _load_rows_ro(
        derived_db, ("parse_ok", "name", "unit"), "official_quota_2017")
    total = len(rows)
    parse_ok = verified = 0
    for flag, name, unit in rows:
        if _is_one(flag):
            parse_ok += 1
            if _nonblank(name) and _nonblank(unit):
                verified += 1
    return {"total": total, "parse_ok": parse_ok, "verified": verified}


# --------------------------------------------------------------------------- M3


def l1_baseline(rows: list[dict], quota_db: str) -> dict:
    """M3：spec §5.4「覆盖内」L1 金额基线。

    每行恰好落入一个桶（恒等式 total == comparable + miss + sum(not_comparable)）：
      · `miss`：剥换编号在库内查不到（命中行的基价不可解析视为无可用价）；
      · `not_comparable.ambiguous`：命中多于一个不同 (归一单位, 基价) 候选；
      · `not_comparable.huan`：原编号含「换」；
      · `not_comparable.unit_mismatch`：库内单位与行单位归一后不同；
      · `not_comparable.no_qty` / `no_amount`：数量缺失/非正、金额缺失；
      · `comparable`：以上全过 → 比 `基价 × qty` 与 `amount`，|差| <= 0.01 记 hit，否则 diff。

    歧义口径参考 test_ambiguous_quota.py「重号且价不同 → 不静默取一条」的精神，
    但本模块按 (归一单位, 基价) 跨库去重，不复用 pricing.py 的单库 (库,编号) 实现。
    `rate` = hit/comparable 一位小数百分比；comparable==0 → "未取到"。
    """
    rows = list(rows or [])
    total = len(rows)
    db_rows, _err = _load_rows_ro(quota_db, ("编号", "单位", "基价"), "quota")

    # 候选 = (归一单位, 可解析基价)；基价不可解析 → 无可用价 → 等同库内查不到
    lookup: dict[str, set] = {}
    for no, unit, base in db_rows:
        key = _strip_huan(no)
        b = _dec(base)
        if key and b is not None:
            lookup.setdefault(key, set()).add((_base_unit(unit), b))

    comparable = hit = diff = miss = 0
    nr = {k: 0 for k in _NOT_COMPARABLE_KEYS}
    for r in rows:
        r = r if isinstance(r, dict) else {}
        code_s = "" if r.get("code") is None else str(r["code"])
        if "换" in code_s:
            nr["huan"] += 1
            continue
        candidates = lookup.get(_strip_huan(code_s), ())
        if not candidates:
            miss += 1
            continue
        if len(candidates) > 1:
            nr["ambiguous"] += 1
            continue
        db_ukey, base = next(iter(candidates))
        if _base_unit(r.get("unit")) != db_ukey:
            nr["unit_mismatch"] += 1
            continue
        qty = _dec(r.get("qty"))
        if qty is None or qty <= 0:
            nr["no_qty"] += 1
            continue
        amount = _dec(r.get("amount"))
        if amount is None:
            nr["no_amount"] += 1
            continue

        comparable += 1
        if abs(base * qty - amount) <= _CENT:                   # 全程 Decimal，无 float
            hit += 1
        else:
            diff += 1

    if comparable == 0:
        rate = "未取到"
    else:
        rate = "%s%%" % (Decimal(hit) * _HUNDRED / Decimal(comparable)).quantize(
            _TENTH, rounding=ROUND_HALF_UP)
    return {"total": total, "comparable": comparable, "hit": hit, "miss": miss,
            "diff": diff, "rate": rate, "not_comparable": nr}


# --------------------------------------------------------------------------- 汇总入口


def run(books: list[dict], quota_db: str, derived_db: str) -> dict:
    """M1/M3 共用同一份（过滤掉非 dict 的）rows，保证两边行数口径一致；M2 只查派生库。"""
    rows = []
    for book in books or []:
        if not isinstance(book, dict):
            continue
        for r in (book.get("rows") or []):
            if isinstance(r, dict):
                rows.append(r)
    codes = [str(r["code"]) for r in rows if r.get("code") is not None]
    return {
        "m1": coverage(codes, quota_db),
        "m2": official_2017(derived_db),
        "m3": l1_baseline(rows, quota_db),
    }
