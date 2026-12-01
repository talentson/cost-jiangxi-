# -*- coding: utf-8 -*-
"""quota_2017_full 名称来源判定与回填（T-20261201-001）。

判定口径：**书↔库 + 同编号 + 同名**，且名称长度 ≥ 4。
长度条件与 `import_glodon_2017.py` 的 `length(trim(名称)) > 3` 保持一致：
3 字同名（如 房建 5-447「天沟板」）当时没有被导入写名，来源仍是 OCR。
因此严格口径 14,212 条，不卡长度为 14,213 条，差的那 1 行就是「天沟板」。
"""
from __future__ import annotations

BOOK_LIB = (
    ("房建", "房屋建筑"),
    ("市政", "市政工程消耗量"),
    ("安装", "通用安装"),
)
GLODON_SOURCE = "PDF文本层直取三费 + 名称:广联达2017明文索引(同书同号同名)"
MIN_NAME_LEN = 4


def _lib_keyword(book: str) -> str | None:
    for prefix, kw in BOOK_LIB:
        if (book or "").startswith(prefix):
            return kw
    return None


def glodon_names(con) -> dict[tuple[str, str], set[str]]:
    """{(库关键词, 编号): {名称}}，只收长度 ≥4 的名称（与导入写入条件一致）。"""
    idx: dict[tuple[str, str], set[str]] = {}
    for lib, code, name in con.execute("SELECT 库, 编号, 名称 FROM quota_2017_glodon"):
        for _, kw in BOOK_LIB:
            if kw in (lib or ""):
                nm = (name or "").strip()
                if len(nm) >= MIN_NAME_LEN:
                    idx.setdefault((kw, (code or "").strip()), set()).add(nm)
    return idx


def classify(con) -> tuple[list[int], list[int]]:
    """返回 (命中广联达的 rowid, 未命中的 rowid)。"""
    idx = glodon_names(con)
    matched: list[int] = []
    unmatched: list[int] = []
    for rowid, book, code, name in con.execute(
            "SELECT rowid, 书, 编号, 名称 FROM quota_2017_full"):
        kw = _lib_keyword(book)
        names = idx.get((kw, (code or "").strip()), set()) if kw else set()
        (matched if (name or "").strip() in names else unmatched).append(rowid)
    return matched, unmatched


def recompute(con, commit: bool = True) -> dict:
    """把命中行的「名称」来源改为广联达明文索引；幂等。"""
    matched, _ = classify(con)
    changed = 0
    for rowid in matched:
        cur = con.execute("SELECT 来源 FROM quota_2017_full WHERE rowid=?", (rowid,)).fetchone()
        if cur is None or cur[0] != GLODON_SOURCE:
            con.execute("UPDATE quota_2017_full SET 来源=? WHERE rowid=?", (GLODON_SOURCE, rowid))
            changed += 1
    if commit:
        con.commit()
    return {"matched": len(matched), "changed": changed}


def counts(con) -> dict:
    matched, unmatched = classify(con)
    return {"from_glodon": len(matched), "other": len(unmatched)}


def note(full_items: int, full_labor: int, from_glodon: int) -> str:
    """health note 与 full_name_from_glodon 同源，不硬编码「名称取自同页 OCR」。"""
    other = max(int(full_items) - int(from_glodon), 0)
    return ("2017/2023 全量条目 %d 条（其中 %d 条带人工费）：三费由 PDF 文本层直取并自校验；"
            "名称 %d 条经广联达 2017 明文索引覆盖（书↔库+同号同名），其余 %d 条为 OCR/std17 候选"
            % (int(full_items), int(full_labor), int(from_glodon), other))
