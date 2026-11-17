# -*- coding: utf-8 -*-
"""用 rapidfuzz 替换自写相似度，比较 2017 召回与耗时（同 36 条金样本）。"""
import sqlite3
import sys
import time

sys.path.insert(0, r"D:\dsh\计价软件")
sys.path.insert(0, r"D:\dsh\计价软件\_pylibs2")
sys.stdout.reconfigure(encoding="utf-8")
from rapidfuzz import fuzz  # noqa: E402
from tools.engine import std17_match as M  # noqa: E402

DB = M.DB
con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
items = M.load_items(con)
std = {it["no"] for it in items}
names = {}
for c, n in con.execute('SELECT "项目编码","项目名称" FROM std13_bill'):
    key = "".join(ch for ch in str(c or "") if ch.isdigit())[:9]
    names.setdefault(key, n or "")
ref = con.execute('SELECT "清单编码","项目特征","定额编号" FROM bill_quota_ref').fetchall()
gold = {}
for code, feat, quota in ref:
    if quota in std:
        gold.setdefault((code, feat or ""), set()).add(quota)
con.close()

SCORERS = {
    "WRatio": lambda a, b: fuzz.WRatio(a, b) / 100.0,
    "token_set": lambda a, b: fuzz.token_set_ratio(a, b) / 100.0,
    "partial": lambda a, b: fuzz.partial_ratio(a, b) / 100.0,
    "token_sort": lambda a, b: fuzz.token_sort_ratio(a, b) / 100.0,
}

for label, fn in SCORERS.items():
    t0 = time.time()
    top1 = top3 = 0
    idf = M.build_idf(items)
    for (code, feat), truth in gold.items():
        chapter = M.chapter_of(code)
        cands = [it for it in items if M._in_chapter(it["no"], chapter)] or items
        tokens = M.hard_tokens(feat)
        if tokens:
            strict = [it for it in cands if M._has_hard(it["name"], tokens)]
            if strict:
                cands = strict
        digits = "".join(ch for ch in str(code) if ch.isdigit())
        nm = names.get(digits[:9], "")
        text = (nm + " " + feat).strip()
        scored = sorted(((it["no"], fn(text, it["name"])) for it in cands), key=lambda x: -x[1])
        got = [no for no, _ in scored[:3]]
        if got[:1] and got[0] in truth:
            top1 += 1
        if set(got) & truth:
            top3 += 1
    dt = time.time() - t0
    n = len(gold)
    print(f"{label:10s} Top1={top1}/{n}={top1/n:.4f} Top3={top3}/{n}={top3/n:.4f} 耗时 {dt:.2f}s")
