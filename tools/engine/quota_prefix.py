# -*- coding: utf-8 -*-
"""定额编号专业前缀：给跨册重号加显式标识，避免「只写编号」带来的张冠李戴。

约定：`<专业码><年份可选>-<原编号>`，例如
    FJ17-1-1-1   房屋建筑与装饰 2017
    SZ17-3-3-23  市政 2017
    AZ17-C1-1    通用安装 2017
    ZS05-B1-204  装饰 2005（神机妙算老库）

不带前缀时行为不变（按 book 定位或优先 2017），保证向后兼容。
"""
from __future__ import annotations

import os
import re
import sqlite3

ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out"))
DB = os.path.join(ROOT, "sjms_quota.sqlite")

# 册名关键词 → (专业码, 年份)
BOOK_RULES = [
    ("房屋建筑与装饰", "FJ", "2017"),
    ("市政工程消耗量", "SZ", "2017"),
    ("通用安装工程消耗量", "AZ", "2017"),
    ("建筑装饰装修工程消耗量", "FJ", "2004"),
    ("安装工程消耗量定额及单位估价", "AZ", "2004"),
    ("市政工程预算定额及单位估价", "SZ", "2006"),
    ("园林工程消耗量", "YL", "2006"),
    ("城市轨道交通", "GD", "2012"),
    ("人民防空", "RF", "2013"),
    ("人防工程预算", "RF", "2006"),
    ("仿古建筑及园林", "FG", "2000"),
    ("房屋修缮", "XS", "2000"),
    ("仿古建筑工程消耗量", "FG", "2023"),
    ("园林绿化工程消耗量", "YL", "2023"),
    ("古建筑修缮", "GJ", "2023"),
    ("文物建筑保护", "WB", "2017"),
    ("建筑与装饰、通用安装、市政工程费用", "FY", "2017"),
    ("养护维修", "YH", ""),
    ("估算指标", "ZB", ""),
    # 神机妙算老库（册名形如「老库:zs2005」）
    ("老库:zs2005", "ZS", "2005"),
    ("老库:az2005", "AZ", "2005"),
    ("老库:tj2005", "TJ", "2005"),
    ("老库:sz2006", "SZ", "2006"),
    ("老库:yl2006", "YL", "2006"),
]


def book_prefix(book: str) -> str:
    """册名 → 前缀码（如「江西2017序列定额 / 江西省房屋建筑…」→ FJ17）。"""
    for kw, code, year in BOOK_RULES:
        if kw in book:
            return code + (year[-2:] if year else "")
    return "QT"            # 其他


PREFIX_RE = re.compile(r"^([A-Z]{2}\d{0,4})-")


def split(code: str) -> tuple[str, str]:
    """拆前缀：返回 (前缀, 原编号)；无前缀返回 ("", code)。"""
    m = PREFIX_RE.match(code or "")
    if m:
        return m.group(1), code[m.end():]
    return "", code or ""


def build_index(db: str = DB) -> int:
    """给索引表加「带前缀编号」列并填充。"""
    con = sqlite3.connect(db)
    try:
        cols = [r[1] for r in con.execute("PRAGMA table_info(quota_index_merged)")]
        if "前缀编号" not in cols:
            con.execute("ALTER TABLE quota_index_merged ADD COLUMN 前缀编号 TEXT")
        rows = con.execute("SELECT 册, 编号 FROM quota_index_merged").fetchall()
        upd = []
        for book, code in rows:
            p = book_prefix(book)
            upd.append((p + "-" + code, book, code))
        con.executemany("UPDATE quota_index_merged SET 前缀编号=? WHERE 册=? AND 编号=?", upd)
        con.execute("CREATE INDEX IF NOT EXISTS idx_qi_prefixed ON quota_index_merged(前缀编号)")
        con.commit()
        n = con.execute("SELECT COUNT(*) FROM quota_index_merged WHERE 前缀编号 IS NOT NULL").fetchone()[0]
    finally:
        con.close()
    return n


def resolve(code: str, db: str = DB) -> dict | None:
    """解析编号：带前缀 → 精确到册；不带 → 返回候选册清单（供调用方决定）。"""
    prefix, raw = split(code)
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        if prefix:
            row = con.execute(
                "SELECT 册, 编号, 名称, 来源 FROM quota_index_merged WHERE 前缀编号=? LIMIT 1",
                (code,)).fetchone()
            if not row:
                return {"状态": "前缀不存在", "前缀": prefix, "编号": raw}
            return {"状态": "OK", "册": row[0], "编号": row[1], "名称": row[2], "来源": row[3]}
        rows = con.execute(
            "SELECT 册, 名称 FROM quota_index_merged WHERE 编号=? "
            "ORDER BY CASE WHEN 册 LIKE '%2017%' THEN 0 ELSE 1 END", (raw,)).fetchall()
        return {"状态": "无前缀", "编号": raw, "候选": [{"册": r[0], "名称": r[1]} for r in rows]}
    finally:
        con.close()


def main() -> int:
    n = build_index()
    print("已填充带前缀编号 %d 条" % n)
    for code in ("FJ17-1-1-1", "SZ17-3-3-23", "AZ17-C1-1", "ZS05-B1-204", "1-1-1"):
        r = resolve(code)
        if r["状态"] == "OK":
            print("   %-14s → %-38s %s" % (code, r["册"][-30:], str(r["名称"])[:20]))
        elif r["状态"] == "无前缀":
            print("   %-14s → 无前缀，候选 %d 册：%s" % (code, len(r["候选"]),
                  "、".join(c["册"][-12:] for c in r["候选"][:3])))
        else:
            print("   %-14s → %s" % (code, r["状态"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
