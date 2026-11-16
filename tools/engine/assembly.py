# -*- coding: utf-8 -*-
"""组价方案 v0：一条清单 → 一组定额子目（不是单标签分类）。

思路（按用户 2026-11-17 指正重做）：
  清单描述（项目特征）拆成若干条款；每条条款各自检索候选定额；
  取并集并按条款覆盖排序，形成一个"套法方案"，允许多条定额、允许同一清单多种套法。

评测口径（代替 Top1）：
  1) 子目召回 Recall = |真实子目 ∩ 方案子目| / |真实子目|
  2) 条款覆盖率 = 有候选命中的条款数 / 条款数
  3) （后续）金额闭合：Σ(定额含量×单价) 与清单综合单价的偏差
"""
from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass, field

from tools.engine.quota_match import suggest
from tools.model.project import BillItem

CLAUSE_SPLIT = re.compile(r"[\n；;。]+|(?<=\d)\s+(?=[\u4e00-\u9fff])")


def split_clauses(feature: str) -> list[str]:
    """项目特征拆条款：按换行/分号/句号切，并去掉序号前缀（1. 2、 ①）。"""
    out = []
    for part in CLAUSE_SPLIT.split(feature or ""):
        text = re.sub(r"^\s*(?:\d+[\.、\)）]|[①②③④⑤⑥⑦⑧⑨⑩])\s*", "", part or "").strip()
        if len(text) >= 2:
            out.append(text)
    return out


@dataclass
class Plan:
    bill_code: str
    clauses: list[str] = field(default_factory=list)
    quotas: list[str] = field(default_factory=list)          # 方案子目（去重、按覆盖排序）
    clause_hits: dict[str, list[str]] = field(default_factory=dict)

    def recall_against(self, truth: set[str]) -> float:
        if not truth:
            return 0.0
        return len(set(self.quotas) & truth) / len(truth)

    def clause_coverage(self) -> float:
        if not self.clauses:
            return 0.0
        return sum(1 for c in self.clauses if self.clause_hits.get(c)) / len(self.clauses)


def build_plan(bill: BillItem, per_clause: int = 3, max_quotas: int = 8) -> Plan:
    """按条款检索并集，产出组价方案。"""
    clauses = split_clauses(bill.feature) or [bill.name]
    plan = Plan(bill_code=bill.code, clauses=clauses)
    counts: dict[str, int] = {}
    order: list[str] = []
    for clause in clauses:
        sub = BillItem(code=bill.code, name=clause, feature=clause, unit=bill.unit,
                       qty=bill.qty, price=bill.price, amount=bill.amount)
        cands = [no for no, _ in suggest(sub, k=per_clause)]
        plan.clause_hits[clause] = cands
        for no in cands:
            if no not in counts:
                order.append(no)
            counts[no] = counts.get(no, 0) + 1
    # 被更多条款命中的子目优先；同分按首次出现顺序
    plan.quotas = sorted(order, key=lambda no: (-counts[no], order.index(no)))[:max_quotas]
    return plan


def evaluate(table: str, limit: int | None = None) -> dict:
    """在金样本上评 Recall / 条款覆盖（真值 = 该清单的全部真实定额编号）。"""
    con = sqlite3.connect(r"file:D:\dsh\计价软件\out\sjms_quota.sqlite?mode=ro", uri=True)
    names = {}
    for code, name, feat in con.execute('SELECT "项目编码","项目名称","项目特征" FROM std13_bill'):
        key = "".join(ch for ch in str(code or "") if ch.isdigit())[:9]
        names.setdefault(key, (str(name or ""), str(feat or "")))
    in_db = {r[0] for r in con.execute("SELECT DISTINCT 编号 FROM quota")}
    cols = [r[1] for r in con.execute(f'PRAGMA table_info("{table}")')]
    code_col = "清单编码" if "清单编码" in cols else "项目编码"
    gold: dict[str, set] = {}
    for code, quota in con.execute(f'SELECT "{code_col}","定额编号" FROM "{table}"'):
        if quota in in_db:
            gold.setdefault(str(code), set()).add(quota)
    con.close()
    items = list(gold.items())
    if limit:
        items = items[:limit]

    recalls, coverages = [], []
    for code, truth in items:
        digits = "".join(ch for ch in code if ch.isdigit())
        name, feat = names.get(digits[:9], ("", ""))
        bill = BillItem(code=code, name=name or "", feature=feat, unit="", qty=0, price=0, amount=0)
        plan = build_plan(bill)
        recalls.append(plan.recall_against(truth))
        coverages.append(plan.clause_coverage())
    n = len(items) or 1
    return {
        "n": len(items),
        "recall_mean": sum(recalls) / n,
        "recall_full": sum(1 for r in recalls if r >= 1.0) / n,
        "coverage_mean": sum(coverages) / n,
    }
