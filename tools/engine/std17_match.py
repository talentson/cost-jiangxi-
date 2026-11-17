# -*- coding: utf-8 -*-
"""2017 定额候选检索 + 用参考库（bill_quota_ref）测召回。

参考库里的定额编号若在 std17_item_v2 存在，就构成一条 2017 金样本：
清单（编码+项目特征）→ 真实 2017 定额。检索只看清单侧信息，不看真值。
"""
from __future__ import annotations

import os
import re
import sqlite3
import sys
from decimal import Decimal

sys.path.insert(0, r"D:\dsh\计价软件")
sys.path.insert(0, r"D:\dsh\计价软件\_pylibs2")
sys.stdout.reconfigure(encoding="utf-8")

from tools.engine.quota_match import _bigram_jaccard, _norm  # noqa: E402

DB = r"D:\dsh\计价软件\out\sjms_quota.sqlite"

CHAPTER_BY_BB = {
    "01": "A1", "02": "A2", "03": "A3", "04": "A4", "05": "A5",
    "06": "A6", "07": "A7", "08": "A8", "09": "A9", "10": "A10", "11": "A11",
}


def chapter_of(code: str) -> str | None:
    """清单编码 → 定额章号（2017 条目既有 A5-1 也有 5-1 两种写法，这里返回纯数字章号）。"""
    digits = "".join(ch for ch in str(code) if ch.isdigit())
    if len(digits) >= 4 and digits.startswith("01"):
        bb = digits[2:4]
        return str(int(bb)) if bb.isdigit() else None
    return None


def _in_chapter(no: str, chapter: str | None) -> bool:
    if not chapter:
        return True
    n = str(no).upper()
    return n.startswith(f"{chapter}-") or n.startswith(f"A{chapter}-")


def load_items(con) -> list[dict]:
    rows = con.execute(
        'SELECT "定额编号","名称","单位","章节","基价" FROM std17_item_v2 WHERE trust=\'A\''
    ).fetchall()
    return [{"no": r[0], "name": r[1] or "", "unit": r[2] or "", "sec": r[3] or "", "base": r[4]}
            for r in rows]


def _bigrams(text: str) -> set[str]:
    t = _norm(text)
    return {t[i:i+2] for i in range(len(t)-1)} if len(t) >= 2 else ({t} if t else set())


def build_idf(items: list[dict]) -> dict[str, float]:
    """按条目名统计 bigram 文档频率，罕见词权重高（避免“泵送预拌混凝土”这类通用词通吃）。"""
    import math
    df: dict[str, int] = {}
    for it in items:
        for g in _bigrams(it["name"]):
            df[g] = df.get(g, 0) + 1
    n = max(1, len(items))
    return {g: math.log((n + 1) / (c + 1)) + 1.0 for g, c in df.items()}


try:  # 成熟库优先：rapidfuzz 的 partial_ratio 在 36 条金样本上 Top3 30.6%，且快两个数量级
    from rapidfuzz import fuzz as _fuzz
except Exception:  # 离线环境无 rapidfuzz 时退回自实现
    _fuzz = None


def score(bill_name: str, bill_feature: str, item: dict, chapter: str | None,
          idf: dict[str, float] | None = None) -> float:
    text = bill_name if not bill_feature else (bill_name + " " + bill_feature)
    if _fuzz is not None and text:
        s = _fuzz.partial_ratio(text, item["name"]) / 100.0
        if _in_chapter(str(item["no"]), chapter):
            s += 0.25 if chapter else 0.0
        return s
    b = _bigrams(text)
    q = _bigrams(item["name"])
    if not b or not q:
        s = 0.0
    elif idf:
        inter = b & q
        w = sum(idf.get(g, 1.0) for g in inter)
        tot = sum(idf.get(g, 1.0) for g in b)
        s = w / tot if tot else 0.0
    else:
        s = len(b & q) / len(b | q)
    if _in_chapter(str(item["no"]), chapter):
        s += 0.25 if chapter else 0.0
    return s


HARD_TOKENS = re.compile(r"(C\d{2}|HRB\d{3}|HPB\d{3}|Φ\d{1,3}|φ\d{1,3}|DN\d{2,4}|[0-9]+(?:\.[0-9]+)?mm|厚度[0-9]+)")


def hard_tokens(text: str) -> list[str]:
    """从清单名称/特征抽硬约束（强度等级、钢筋型号、管径、厚度）。

    这些是“对不上就不能用”的条件，不参与加权，直接做过滤。
    """
    seen = []
    for m in HARD_TOKENS.finditer(text or ""):
        t = m.group(1).upper().replace("Φ", "Φ")
        if t not in seen:
            seen.append(t)
    return seen


def _has_hard(item_name: str, tokens: list[str]) -> bool:
    up = (item_name or "").upper()
    return all(t in up for t in tokens)


def suggest(items: list[dict], code: str, name: str, feature: str, k: int = 5, idf: dict[str, float] | None = None):
    chapter = chapter_of(code)
    cands = [it for it in items if _in_chapter(str(it["no"]), chapter)]
    if len(cands) < 30:
        cands = items
    # 硬约束：强度等级/钢筋型号/管径/厚度，候选必须全部满足；一条都不满足就退回不加约束
    tokens = hard_tokens((name or "") + " " + (feature or ""))
    if tokens:
        strict = [it for it in cands if _has_hard(it["name"], tokens)]
        if strict:
            cands = strict
    scored = sorted(((it["no"], score(name, feature, it, chapter, idf)) for it in cands),
                    key=lambda x: -x[1])
    return [no for no, sc in scored[:k] if sc > 0]


def main() -> int:
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    items = load_items(con)
    std = {it["no"] for it in items}
    names = {}
    for c, n in con.execute('SELECT "项目编码","项目名称" FROM std13_bill'):
        key = "".join(ch for ch in str(c or "") if ch.isdigit())[:9]
        names.setdefault(key, n or "")
    ref = con.execute(
        'SELECT "清单编码","项目特征","定额编号" FROM bill_quota_ref'
    ).fetchall()
    gold: dict[tuple[str, str], set[str]] = {}
    for code, feat, quota in ref:
        if quota in std:
            gold.setdefault((code, feat or ""), set()).add(quota)
    total = len(gold)
    if not total:
        print("参考库中没有落在 2017 条目库的编号，无法评测")
        return 2
    idf = build_idf(items)
    top1 = top3 = 0
    misses = []
    for (code, feat), truth in gold.items():
        digits = "".join(ch for ch in str(code) if ch.isdigit())
        nm = names.get(digits[:9], "")
        got = suggest(items, code, nm, feat, k=3, idf=idf)
        if got[:1] and got[0] in truth:
            top1 += 1
        if set(got[:3]) & truth:
            top3 += 1
        else:
            misses.append((code, feat[:30], "|".join(sorted(truth)), "|".join(got)))
    print(f"2017 金样本（参考库∩2017 条目）：{total} 条清单")
    print(f"Top1 = {top1}/{total} = {top1/total:.4f}")
    print(f"Top3 = {top3}/{total} = {top3/total:.4f}")
    for m in misses[:5]:
        print("   miss:", m)
    con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
