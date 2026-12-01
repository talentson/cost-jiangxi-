# -*- coding: utf-8 -*-
"""清单 → 定额候选推荐：在指定专业册里按名称相似度找 Top N 定额。

仅作候选提示，不自动采用；带相似度分数与单位一致性标记。
"""
from __future__ import annotations

import os
import re
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, r"D:/dsh/计价软件/_pylibs2")
ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out"))
DB = os.path.join(ROOT, "sjms_quota.sqlite")


def _clean(s: str) -> str:
    t = re.sub(r"[（(][^）)]{0,24}[)）]", "", str(s or ""))
    t = re.sub(r"[\s　,，。、]+", "", t)
    return t


def template_hits(bill_name: str, db: str = DB) -> list[dict]:
    """先查历史组价模板（同类清单曾用过的定额组合）。"""
    import importlib.util as _iu
    here = os.path.dirname(os.path.abspath(__file__))
    try:
        sp = _iu.spec_from_file_location("qt", os.path.join(here, "quota_templates.py"))
        qt = _iu.module_from_spec(sp)
        sp.loader.exec_module(qt)
        hits = qt.lookup(bill_name, db=db)
    except Exception:                                        # noqa: BLE001
        return []
    out = []
    for h in hits:
        out.append({"编号": ",".join(h["定额组合"]), "名称": "历史组价模板",
                    "单位": "", "相似度": 100.0, "来源": "模板",
                    "出现次数": h["出现次数"]})
    return out


def suggest(bill_name: str, prefix: str = "", topk: int = 5, db: str = DB) -> list[dict]:
    """在 prefix 对应册里找名称最相似的定额（历史模板优先排在前面）。"""
    from rapidfuzz import fuzz, process
    if not os.path.isfile(db):
        return []
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        # prefix 可以是「专业缩写」（FJ）或「专业+年份」（FJ17）；
        # 传缩写时覆盖该专业所有年份册，避免工程用 2004 而只推 2017
        if prefix and len(prefix) <= 2:
            pat = prefix + "%"
        elif prefix:
            pat = prefix + "-%"
        else:
            pat = "%"
        sql = ("SELECT 编号, 名称, 单位, 册 FROM quota_index_merged "
               "WHERE 前缀编号 LIKE ? AND 有消耗量=1")
        rows = con.execute(sql, (pat,)).fetchall()
    finally:
        con.close()
    if not rows:
        return []
    names = [_clean(r[1]) for r in rows]
    q = _clean(bill_name)
    hits = process.extract(q, names, scorer=fuzz.token_set_ratio, limit=topk)
    out = template_hits(bill_name, db=db)
    for _n, score, idx in hits:
        code, name, unit, book = rows[idx]
        # 还原带前缀编号
        con2 = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        try:
            row = con2.execute("SELECT 前缀编号 FROM quota_index_merged WHERE 册=? AND 编号=? LIMIT 1",
                               (book, code)).fetchone()
        finally:
            con2.close()
        full = row[0] if row and row[0] else code
        out.append({"编号": full, "名称": name, "单位": unit,
                    "相似度": round(score, 1), "册": book.split("/")[-1].strip()[:24]})
    return out


def main() -> int:
    for name, pre in (("钢梯", "FJ"), ("现浇混凝土矩形梁", "FJ"), ("镀锌钢管", "AZ")):
        print("=== %s（%s）" % (name, pre))
        for s in suggest(name, pre, 3):
            print("   %5.1f  %-12s %-30s %s" % (s["相似度"], s["编号"], str(s["名称"])[:28], s["单位"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
