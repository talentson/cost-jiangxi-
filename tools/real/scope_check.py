# -*- coding: utf-8 -*-
"""疑似漏项检查（G5）：该有而根本没列的清单项。

两条路子，都不需要图纸，也都不下定性：

一、**父子伴随法**（本项目内部自洽性）
    某项出现了，按施工工序它必然伴随的另一项却没出现 → 疑似漏项。
    例：有排水管道却没有检查井/雨水口；有沥青面层却没有透层/粘层；有面层却没有基层。

二、**同类工程基线法**（跨本对比）
    同一批同类工程里，某构件类在 ≥80% 的工程中都出现，而某一本完全没有 → 疑似漏项。
    基线由数据自己算出来，不是拍脑袋列的必查清单。

纪律（照上游 boq-check-rules.md §三 第 5 条 + 本组规矩）：
  * 没有图纸、设计说明、招标范围时**不得认定完整漏项**，只能写「疑似，需补资料核实」；
  * 可能已含在综合单价、措施费、暂估价、专业分包或甲供范围内的，一律写「需人工确认」；
  * 只报「整个构件类缺失」，不报「某一条漏了」——后者没有图纸判不了。
"""
import re

# 父子伴随规则：(父条件名, 父条件正则, 应伴随关键词, 缺失说明, 可能已含于)
COMPANIONS = [
    ("排水管道", re.compile(r"(管道|排水管|雨水管|污水管|支管)"),
     ["检查井", "雨水口", "窨井", "井盖"],
     "有排水管道却未见检查井/雨水口：管道必设检查井与雨水口，否则无法计量与验收",
     "可能已含在管道综合单价或按实计量，需人工确认"),
    ("沥青面层", re.compile(r"(沥青混凝土|SBS|改性沥青|沥青面层)"),
     ["透层", "粘层", "封层"],
     "有沥青面层却未见透层/粘层：各结构层之间必设粘结层",
     "可能已含在面层综合单价，需人工确认"),
    ("面层", re.compile(r"(沥青混凝土|水泥混凝土.*路面|面层)"),
     ["基层"],
     "有面层却未见基层：道路结构层不完整",
     "可能分标段实施或不在本合同范围，需人工确认"),
    ("基层", re.compile(r"(基层|水稳|级配碎石)"),
     ["路床", "整形", "碾压", "垫层"],
     "有基层却未见路床整形/碾压：基层下应有路床处理",
     "可能已含在土方或基层综合单价，需人工确认"),
    ("管道敷设", re.compile(r"(管道|排水管|波纹管)"),
     ["回填", "砂垫层", "基础"],
     "有管道却未见基础/砂垫层/回填：管道基础与沟槽回填是独立工序",
     "可能已含在管道综合单价，需人工确认"),
    ("拆除", re.compile(r"(拆除|铣刨|凿除)"),
     ["外运", "运距", "弃土", "石渣"],
     "有拆除却未见外运/运距：拆除物外运是独立子目",
     "可能已含在拆除综合单价，需人工确认"),
]

BASELINE_MIN_RATIO = 0.8     # 同类工程中出现的比例 ≥80% 才算基线
MIN_BOOKS_FOR_BASELINE = 5   # 少于 5 本不算基线（样本不足会把偶然当规律）


def _hay(item):
    return (str(item.get("name") or "") + " " + str(item.get("feature") or ""))


def categories_of(rows):
    """本工程实际出现了哪些构件关键词（用于基线法）。"""
    from feature_check import SPECIALTY_RULES  # 复用 G4 的构件表，不另立一套
    hay = " ".join(_hay(x) for x in rows)
    got = set()
    for rule in SPECIALTY_RULES:
        if rule["match"].search(hay):
            got.add(rule["专业"])
    return got


def companion_check(rows):
    """父子伴随法：只在本工程内部判。"""
    hay = " ".join(_hay(x) for x in rows)
    hits = []
    for parent_name, parent_rx, companions, why, may_be_in in COMPANIONS:
        if not parent_rx.search(hay):
            continue
        if any(re.search(c, hay) for c in companions):
            continue
        hits.append({"父项": parent_name, "应伴随其一": companions,
                     "说明": why, "可能已含于": may_be_in,
                     "定性": "疑似漏项·需补资料核实"})
    return hits


def baseline_check(book_rows):
    """同类工程基线法。book_rows = {书名: rows}。"""
    if len(book_rows) < MIN_BOOKS_FOR_BASELINE:
        return {"适用": False, "原因": "样本 %d 本 < %d 本，不建基线" % (
            len(book_rows), MIN_BOOKS_FOR_BASELINE)}, {}
    cats = {b: categories_of(rows) for b, rows in book_rows.items()}
    freq = {}
    for s in cats.values():
        for c in s:
            freq[c] = freq.get(c, 0) + 1
    baseline = sorted(c for c, n in freq.items()
                      if n / len(cats) >= BASELINE_MIN_RATIO)
    miss = {}
    for b, s in cats.items():
        lack = [c for c in baseline if c not in s]
        if lack:
            miss[b] = lack
    return {"适用": True, "本数": len(cats), "基线构件类": baseline,
            "基线门槛": "≥%.0f%% 本出现" % (BASELINE_MIN_RATIO * 100),
            "命中": miss}, cats


def analyze(rows):
    """单本：只跑父子伴随法（基线法需要整批，见 baseline_check）。"""
    hits = companion_check(rows)
    flags = ["疑似漏项·%s：%s（%s）" % (h["父项"], h["说明"], h["可能已含于"]) for h in hits]
    return {"父子伴随": hits, "疑似": flags,
            "note": "只判『整个构件类缺失』；无图纸/招标范围不得认定完整漏项，全部标疑似。"}
