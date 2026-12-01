# -*- coding: utf-8 -*-
"""2017 定额真实组价：从 quota_consum_full 装载 NormItem，用 20_calc 的算法算完整造价。

用途：
1) 直接给 2017 子目算基价/人工费/材料费/机械费（与 quota_2017_full 三费对账）；
2) 换成信息价后重算材料费，得到价差影响。
"""
from __future__ import annotations

import importlib.util
import os
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out"))
DB = os.path.join(ROOT, "sjms_quota.sqlite")

spec = importlib.util.spec_from_file_location("calc", os.path.join(HERE, "20_calc.py"))
calc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(calc)

KIND = {"1": "人工", "2": "材料", "3": "机械"}


def load_norm(code: str, qty: float = 1.0, *, book: str = "", price_overrides: dict | None = None,
              include_main: bool = False, db: str = DB) -> "calc.NormItem | None":
    """按「册 + 子目编号」装载 NormItem（同号在不同册含义不同，必须限定册）。"""
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        # 先锁定唯一册：同编号可能同时存在于多册，SUM 会把它们混算（3-3-23 曾因此 5119.65 vs 正确 3607.18）
        bsql = "SELECT DISTINCT 册 FROM quota_consum_full WHERE 子目编号=?"
        bargs = [code]
        if book:
            bsql += " AND 册 LIKE ?"
            bargs.append("%" + book + "%")
        bsql += " ORDER BY 册"
        books = [r[0] for r in con.execute(bsql, bargs)]
        if not books:
            return None
        use_book = books[0]
        rows = con.execute(
            "SELECT 子目名称, 子目单位, 人材机名称, 人材机单位, 单价, 消耗量, 类别 "
            "FROM quota_consum_full WHERE 子目编号=? AND 册=? ORDER BY CAST(类别 AS INTEGER)",
            (code, use_book)).fetchall()
    finally:
        con.close()
    if not rows:
        return None
    # 同号多册时只取第一个册，避免混算
    book_used = rows[0][0]
    name, unit = rows[0][0], rows[0][1]
    cons = []
    for _n0, _u0, nm, u, price, q, kind in rows:
        k = KIND.get(str(kind))
        if not k:
            if not include_main:
                continue
            k = "材料"
        p = float(price or 0)
        if price_overrides and nm in price_overrides:
            p = float(price_overrides[nm])
        cons.append(calc.Consumption(kind=k, name=nm, qty=float(q or 0), price=p, unit=u or ""))
    return calc.NormItem(code=code, name=name, unit=unit or "", qty=qty, consumptions=cons)


BOOK_MAP = {"房建": "房屋建筑%消耗量定额%2017", "市政": "市政工程消耗量%2017",
            "安装": "通用安装工程消耗量%2017"}


KIND_PREFIX = {"A": "人工", "B": "材料", "C": "机械"}


def load_norm_legacy(code: str, qty: float = 1.0, *, db: str = DB) -> "calc.NormItem | None":
    """老库回退装载：quota（基价/单位系数）+ consumption（人材机明细）。

    广联达导出（quota_consum_full）与神机妙算（quota/consumption）是两套编号体系，
    B1-204 / A6-29 这类编号只在老库里。类别由材料名前缀推断（A人工/B材料/C机械）。
    """
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        head = con.execute("SELECT 名称, 单位, 单位系数 FROM quota WHERE 编号=? LIMIT 1",
                           (code,)).fetchone()
        if not head:
            return None
        rows = con.execute(
            "SELECT 名称, 单位, 数量, 单价 FROM consumption WHERE 定额编号=?",
            (code,)).fetchall()
    finally:
        con.close()
    if not rows:
        return None
    name, unit, factor = head[0], head[1] or "", float(head[2] or 1)
    cons = []
    for nm, u, q, price in rows:
        kind = KIND_PREFIX.get(str(nm or "")[:1], "材料")
        cons.append(calc.Consumption(kind=kind, name=str(nm or ""), qty=float(q or 0),
                                     price=float(price or 0), unit=str(u or "")))
    return calc.NormItem(code=code, name=name, unit=unit, qty=qty, consumptions=cons)


def code_warnings(code: str, db: str = DB) -> list:
    """编号风险提示：同名异价 / 多册歧义（供调用方在结果里带出）。"""
    warns = []
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        cols = [r[1] for r in con.execute("PRAGMA table_info(quota_index_merged)")]
        if "同名异价" not in cols:
            return warns
        rows = con.execute(
            "SELECT 册, 基价 FROM quota_index_merged WHERE 编号=? AND 同名异价=1", (code,)).fetchall()
        if rows:
            prices = sorted({r[1] for r in rows if r[1]})
            warns.append({"提示": "同名异价", "册数": len(rows),
                          "基价区间": [prices[0], prices[-1]] if prices else []})
        n = con.execute("SELECT COUNT(DISTINCT 册) FROM quota_index_merged WHERE 编号=?",
                        (code,)).fetchone()[0]
        if n > 1:
            warns.append({"提示": "多册同名编号", "册数": n})
    except sqlite3.OperationalError:
        pass
    finally:
        con.close()
    return warns


def load_norm_any(code: str, qty: float = 1.0, *, book: str = "", db: str = DB):
    """统一装载：用 quota_index_merged 判定来源后定向加载（避免每次盲试两套库）。

    编号可带专业前缀（FJ17- / SZ17- / AZ17- / ZS05- …），带前缀时精确定位到册；
    不带前缀时按 book 或优先 2017 处理。
    """
    if not (code or "").strip():
        return None                     # 空编号直接拒绝，避免 LIKE '' 匹配全库
    import importlib.util as _iu
    import os as _os
    _here = _os.path.dirname(_os.path.abspath(__file__))
    try:
        _sp = _iu.spec_from_file_location("qp", _os.path.join(_here, "quota_prefix.py"))
        qp = _iu.module_from_spec(_sp)
        _sp.loader.exec_module(qp)
        prefix, raw = qp.split(code)
    except Exception:                                        # noqa: BLE001
        prefix, raw = "", code
    if prefix:
        info = qp.resolve(code, db=db)
        if info.get("状态") != "OK":
            return None
        code = info["编号"]
        book = info["册"]
    src = None
    try:
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        try:
            # 按「册 + 编号」定位；给了 book 就优先该册，未给则优先广联达 2017
            if book:
                row = con.execute(
                    "SELECT 来源 FROM quota_index_merged WHERE 编号=? AND 册 LIKE ? LIMIT 1",
                    (code, "%" + book + "%")).fetchone()
            else:
                row = con.execute(
                    "SELECT 来源 FROM quota_index_merged WHERE 编号=? "
                    "ORDER BY CASE WHEN 册 LIKE '%2017%' THEN 0 ELSE 1 END LIMIT 1",
                    (code,)).fetchone()
            src = row[0] if row else None
        finally:
            con.close()
    except sqlite3.OperationalError:
        src = None
    if src == "老库":
        it = load_norm_legacy(code, qty, db=db)
        if it:
            return it
    it = load_norm(code, qty, book=book, db=db)
    if it:
        return it
    return load_norm_legacy(code, qty, db=db)


def compare_with_three_fee(code: str, book: str = "", db: str = DB) -> dict:
    """用消耗量算出的三费 vs quota_2017_full 的三费表（按册匹配）。"""
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    row = con.execute("SELECT 基价, 人工费, 材料费, 机械费, 书 FROM quota_2017_full WHERE 编号=?",
                      (code,)).fetchone()
    con.close()
    if row and not book:
        book = BOOK_MAP.get(str(row[4] or "")[:2], "")
    item = load_norm(code, book=book)
    if not item:
        return {"编号": code, "状态": "无消耗量"}
    c = item.cost()
    if not row:
        return {"编号": code, "名称": item.name, "算得基价": c["定额基价"], "状态": "三费表无此编号"}
    base, l, m, mc = [float(x or 0) for x in row[:4]]
    diff = round(c["定额基价"] - base, 2)
    return {"编号": code, "名称": item.name, "算得": c["定额基价"], "三费表基价": base,
            "差额": diff, "一致": abs(diff) <= max(0.05 * base, 0.02),
            "算得人工": c["人工费"], "表人工": l,
            "算得材料": c["材料费"], "表材料": m,
            "算得机械": c["机械费"], "表机械": mc}


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--code", default="")
    ap.add_argument("--sample", type=int, default=0, help="抽样校验 N 条")
    a = ap.parse_args()
    if a.code:
        r = compare_with_three_fee(a.code)
        for k, v in r.items():
            print("  %-8s %s" % (k, v))
        return 0
    if a.sample:
        con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
        codes = [r[0] for r in con.execute(
            "SELECT DISTINCT 子目编号 FROM quota_consum_full WHERE 册 LIKE '%2017%' LIMIT ?", (a.sample,))]
        con.close()
        ok = skip = 0
        for c in codes:
            r = compare_with_three_fee(c)
            if not r.get("三费表基价"):
                skip += 1
                continue
            ok += 1 if r.get("一致") else 0
            print("  %-10s %-24s 算得 %8.2f 表 %8.2f %s"
                  % (c, str(r.get("名称"))[:22], r.get("算得", 0), r.get("三费表基价", 0),
                     "✓" if r.get("一致") else "✗"))
        print("抽样 %d 条（跳过基价 0 的 %d 条），一致 %d（%.0f%%）"
              % (len(codes), skip, ok, 100.0 * ok / max(len(codes) - skip, 1)))
        return 0
    print("用法：--code 1-1 或 --sample 20")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
