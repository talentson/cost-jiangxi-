# -*- coding: utf-8 -*-
"""清单→定额候选匹配基线。

算法（纯标准库）：编码前缀（清单编码前 6/9 位对应定额章）
+ 名称二元组相似（difflib + 字 bigram）
+ 特征/名称关键词在定额名称与工作内容中的加权。

数据：out/sjms_quota.sqlite 只读（mode=ro），不写库、不产出审定件。
"""
from __future__ import annotations

import difflib
import os
import re
import sqlite3
from typing import Iterable

from tools.model.project import BillItem

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(os.path.dirname(HERE))
DB_PATH = os.path.join(WS, "out", "sjms_quota.sqlite")

_PUNCT = re.compile(
    r"[\s\-_/\\,，.。;；:：、|｜()（）\[\]【】{}<>《》'\"“”‘’^~·•*#@＋+×x"
    r"\x00-\x1f\x7f]+"
)
_TOKEN_SPLIT = re.compile(
    r"[\s\-_/\\,，.。;；:：、|｜()（）\[\]【】{}<>《》'\"“”‘’^~·•*#@＋+×]+"
)

# 房屋建筑与装饰清单章（编码第 3–4 位）→ 2004 土建定额章号
_CHAPTER_BY_BB = {
    "01": "A1",  # 土石方
    "02": "A2",  # 地基/桩
    "03": "A3",  # 砌筑
    "04": "A4",  # 混凝土及钢筋混凝土
    "05": "A5",
    "06": "A6",  # 金属结构
    "07": "A7",  # 屋面及防水
    "08": "A8",  # 防腐保温
    "09": "A9",  # 楼地面
    "10": "A10",
}

_Quota = dict  # no, names, work, libs
_QUOTAS: list[dict] | None = None
_STD13: dict[str, str] | None = None


def _db() -> sqlite3.Connection | None:
    if not os.path.exists(DB_PATH):
        return None
    uri = "file:%s?mode=ro" % DB_PATH.replace("\\", "/")
    con = sqlite3.connect(uri, uri=True)
    return con


def _norm(text: str) -> str:
    return _PUNCT.sub("", (text or "").strip().lower())


def _bigrams(text: str) -> set[str]:
    t = _norm(text)
    if len(t) < 2:
        return {t} if t else set()
    return {t[i : i + 2] for i in range(len(t) - 1)}


def _bigram_jaccard(a: str, b: str) -> float:
    ba, bb = _bigrams(a), _bigrams(b)
    if not ba or not bb:
        return 0.0
    inter = len(ba & bb)
    if not inter:
        return 0.0
    return inter / len(ba | bb)


def _name_sim(bill_name: str, quota_name: str) -> float:
    if not bill_name or not quota_name:
        return 0.0
    bn, qn = _norm(bill_name), _norm(quota_name)
    if not bn or not qn:
        return 0.0
    if bn == qn:
        return 1.0
    jaccard = _bigram_jaccard(bill_name, quota_name)
    ratio = difflib.SequenceMatcher(None, bn, qn).ratio()
    # 召回优先：定额名称常是清单名称的超集（"现浇压顶模板" vs "现浇圈梁压顶 直形 九夹板模板(木撑)"），
    # 整串相似度会把它压下去，改用清单侧 bigram 召回率主导。
    bb, bq = _bigrams(bill_name), _bigrams(quota_name)
    recall = len(bb & bq) / len(bb) if bb else 0.0
    score = 0.45 * recall + 0.25 * jaccard + 0.30 * ratio
    if bn in qn or qn in bn:
        score = max(score, 0.88 if min(len(bn), len(qn)) >= 4 else 0.75)
    return score


def _keywords(*parts: str) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for part in parts:
        for tok in _TOKEN_SPLIT.split(part or ""):
            tok = tok.strip()
            if len(tok) < 2:
                continue
            key = _norm(tok)
            if len(key) < 2 or key in seen:
                continue
            seen.add(key)
            out.append(tok)
    return out


def _chapter_from_bill(code: str) -> str | None:
    raw = (code or "").strip().upper()
    if not raw:
        return None
    if raw.startswith("AB") or raw.startswith("AA"):
        return "A10"
    digits = "".join(ch for ch in raw if ch.isdigit())
    if len(digits) >= 4 and digits.startswith("01"):
        return _CHAPTER_BY_BB.get(digits[2:4])
    return None


def _prefix6_9(code: str) -> tuple[str, str]:
    digits = "".join(ch for ch in (code or "") if ch.isdigit())
    p6 = digits[:6] if len(digits) >= 6 else ""
    p9 = digits[:9] if len(digits) >= 9 else ""
    return p6, p9


def _load_quotas() -> list[dict]:
    global _QUOTAS
    if _QUOTAS is not None:
        return _QUOTAS
    merged: dict[str, dict] = {}
    con = _db()
    if con is not None:
        try:
            rows = con.execute(
                "SELECT 库, 编号, 名称, 工作内容, 单位 FROM quota "
                "WHERE 编号 IS NOT NULL AND TRIM(编号) != ''"
            ).fetchall()
        finally:
            con.close()
        for lib, no, name, work, unit in rows:
            no = str(no).strip()
            name = name or ""
            work = work or ""
            rec = merged.get(no)
            if rec is None:
                merged[no] = {
                    "no": no,
                    "names": [name] if name else [],
                    "work": work, "unit": (unit or ""),
                    "libs": [lib] if lib else [],
                }
            else:
                if name and name not in rec["names"]:
                    rec["names"].append(name)
                if work:
                    rec["work"] = (rec["work"] + "\n" + work) if rec["work"] else work
                if lib and lib not in rec["libs"]:
                    rec["libs"].append(lib)
    _QUOTAS = list(merged.values())
    return _QUOTAS


_CHAPTER_CACHE: dict[str, list[dict]] = {}


def _chapter_candidates(chapter: str | None) -> list[dict]:
    """按定额章前缀（如 A3）取候选并缓存；命中太少时退回全量。"""
    quotas = _load_quotas()
    if not chapter:
        return quotas
    key = chapter.upper()
    if key in _CHAPTER_CACHE:
        return _CHAPTER_CACHE[key]
    prefix = key + "-"
    subset = [q for q in quotas if q["no"].upper().startswith(prefix)]
    if len(subset) < 30:
        subset = quotas
    _CHAPTER_CACHE[key] = subset
    return subset


def _load_std13() -> dict[str, str]:
    """用 13 清单官方条目（按前 9 位编码）补充特征/工作内容，只读。"""
    global _STD13
    if _STD13 is not None:
        return _STD13
    _STD13 = {}
    con = _db()
    if con is None:
        return _STD13
    try:
        tables = {
            r[0] for r in con.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        if "std13_bill" not in tables:
            return _STD13
        cols = [r[1] for r in con.execute("PRAGMA table_info(std13_bill)")]
        code_col = next((c for c in cols if c in ("编码", "项目编码", "清单编码")), None)
        if not code_col:
            return _STD13
        text_cols = [c for c in cols if c in ("名称", "项目名称", "项目特征", "特征", "工作内容", "计算规则", "单位")]
        if not text_cols:
            return _STD13
        select = ", ".join('"%s"' % c for c in [code_col] + text_cols)
        for row in con.execute("SELECT %s FROM std13_bill" % select):
            code = "".join(ch for ch in str(row[0] or "") if ch.isdigit())
            if len(code) < 9:
                continue
            blob = " ".join(str(row[i] or "") for i in range(1, len(row)))
            key9 = code[:9]
            if key9 in _STD13:
                _STD13[key9] = _STD13[key9] + " " + blob
            else:
                _STD13[key9] = blob
            key6 = code[:6]
            # 6 位只作弱补充，避免整章噪音；仅在尚未写入时放名称类短文本
            if key6 not in _STD13:
                _STD13[key6] = blob
    except sqlite3.Error:
        _STD13 = {}
    finally:
        con.close()
    return _STD13


def _keyword_score(keywords: Iterable[str], names: list[str], work: str) -> float:
    if not keywords:
        return 0.0
    name_blob = _norm(" ".join(names))
    work_blob = _norm(work)
    score = 0.0
    for kw in keywords:
        kn = _norm(kw)
        if len(kn) < 2:
            continue
        if kn in name_blob:
            score += 0.12
        elif kn in work_blob:
            score += 0.06
    return min(score, 0.36)


def _quota_chapter_match(no: str, chapter: str | None) -> float:
    if not chapter or not no:
        return 0.0
    n = no.strip().upper()
    ch = chapter.strip().upper()
    if n.startswith(ch + "-") or n.startswith(ch + "－"):
        return 0.28
    return 0.0


def _score(bill: BillItem, quota: dict, chapter: str | None, keywords: list[str], extra_text: str) -> float:
    names = quota["names"] or [""]
    best_name = max((_name_sim(bill.name, n) for n in names), default=0.0)
    if extra_text:
        best_name = max(best_name, max((_name_sim(extra_text, n) for n in names), default=0.0) * 0.7)
    kw = _keyword_score(keywords, names, quota.get("work") or "")
    ch = _quota_chapter_match(quota["no"], chapter)
    # 项目特征与定额名称的相似度（特征里常写材质/规格，是区分同章子目的关键）
    feat = 0.0
    if bill.feature:
        feat = max((_name_sim(bill.feature, n) for n in names), default=0.0)
    # 单位一致加分 / 不一致轻微减分（清单单位与定额单位口径通常相同或为其倍数）
    bu, qu = _norm(bill.unit), _norm(quota.get("unit", ""))
    unit_adj = 0.10 if (bu and qu and bu == qu) else (-0.05 if (bu and qu) else 0.0)
    return best_name + kw + ch + 0.30 * feat + unit_adj


def suggest(bill: BillItem, k: int = 5) -> list[tuple[str, float]]:
    """为一条清单返回 Top-k 定额候选（编号, 置信度）。"""
    if k <= 0:
        return []
    quotas = _load_quotas()
    if not quotas:
        return []
    chapter = _chapter_from_bill(bill.code)
    # 按章裁剪候选：清单编码能定位到某章时只在该章内排序（24k 全量打分会让批量评测跑成小时级）
    candidates = _chapter_candidates(chapter) if chapter else quotas
    p6, p9 = _prefix6_9(bill.code)
    std13 = _load_std13()
    extra = " ".join(t for t in (std13.get(p9, ""), std13.get(p6, "") if not p9 else "") if t)
    keywords = _keywords(bill.feature, bill.name, extra)
    scored: list[tuple[str, float]] = []
    for quota in candidates:
        s = _score(bill, quota, chapter, keywords, extra)
        if s <= 0:
            continue
        scored.append((quota["no"], s))
    scored.sort(key=lambda x: (-x[1], x[0]))
    top = scored[:k]
    if not top:
        return []
    peak = top[0][1] or 1.0
    return [(no, float(min(1.0, score / peak if peak else score))) for no, score in top]
