# -*- coding: utf-8 -*-
"""把 gld.sqlite.std_conv 解析成「换算规则 + 动作」两级结构（v2）。

原始字段：series / book / rec_id / name / descr / coef
descr 真实文法（实测）：
    <条件描述>  <动作1>,<动作2>,…
  动作形如：
    人工*1.2                      → 人工消耗量 ×1.2
    机械[J00112]换为[J00053] 含量*1.02
    材料[C00065] 含量为0
    材料[C00075] 含量*1.25
    人工*1.1                     （多个动作用逗号连接）
  一个 rec_id 下同一 descr 会重复 N 次（每个子目挂一条），需去重。

输出：
  out\\conversion_rule.csv    规则级：序列/册/记录/原文/条件/类型/动作数/状态
  out\\conversion_action.csv  动作级：规则ID/对象/对象代号/操作/数值
  out\\conversion_rule.md     统计与样例
  out\\conversion_rule_stats.json
"""

import csv
import json
import os
import re
import sqlite3
from collections import Counter, defaultdict

DB = r"D:\dsh\计价软件\out\gld.sqlite"
OUT_RULE = r"D:\dsh\计价软件\out\conversion_rule.csv"
OUT_ACT = r"D:\dsh\计价软件\out\conversion_action.csv"
OUT_MD = r"D:\dsh\计价软件\out\conversion_rule.md"
OUT_JSON = r"D:\dsh\计价软件\out\conversion_rule_stats.json"

NUM = r"(\d+(?:\.\d+)?)"
ACTION_RE = re.compile(
    r"(人工|材料|机械|管理费|利润|人材机)\s*"
    r"(?:\[([0-9A-Za-z_\-\u4e00-\u9fa5]+)\])?\s*"
    r"(含量\s*\*\s*" + NUM + r"|含量为\s*0|含量\s*[+\-]\s*" + NUM +
    r"|换为\s*\[([0-9A-Za-z_\-\u4e00-\u9fa5]+)\]|\*\s*" + NUM + r")")

MIX_KW = r"强度等级|标号|配合比|配比|混凝土|砂浆|水泥浆|C\d{2,3}|M\d{1,2}|MU\d"
DIM_KW = r"厚度|每增|每减|每增减|运距|截面|高度|超高|层高|深度|直径|管径|跨度|檐高|≤|≥|＜|＞|<|>"

OBJ_NORMAL = {"人工": "人工", "材料": "材料", "机械": "机械",
              "管理费": "管理费", "利润": "利润", "人材机": "人材机"}


def parse_actions(descr):
    """返回 (actions, unmatched_text)"""
    actions = []
    spans = []
    for m in ACTION_RE.finditer(descr):
        obj = OBJ_NORMAL.get(m.group(1), m.group(1))
        code = m.group(2) or ""
        raw = re.sub(r"\s+", "", m.group(3))
        op, value = None, None
        if raw.startswith("换为"):
            op, value = "REPLACE", m.group(6)
        elif raw.startswith("含量为0"):
            op, value = "ZERO", "0"
        elif raw.startswith("含量+"):
            op, value = "DELTA", re.search(NUM, raw).group(1)
        elif raw.startswith("含量-"):
            op, value = "DELTA", "-" + re.search(NUM, raw).group(1)
        elif raw.startswith("含量*"):
            op, value = "COEF", re.search(NUM, raw).group(1)
        elif raw.startswith("*"):
            op, value = "COEF", m.group(7)
        actions.append({"object": obj, "code": code, "op": op, "value": value})
        spans.append((m.start(), m.end()))
    condition = descr
    for a, b in reversed(spans):
        condition = condition[:a] + condition[b:]
    condition = re.sub(r"[，,；;、]+", "，", condition).strip(" ，,")
    condition = re.sub(r"\s+", " ", condition)
    return actions, condition


def rule_type(condition, actions):
    ops = {a["op"] for a in actions}
    if "REPLACE" in ops:
        return "REPLACE"
    if "ZERO" in ops or "DELTA" in ops:
        return "QTY"
    if re.search(MIX_KW, condition):
        return "MIX"
    if re.search(DIM_KW, condition):
        return "DIM"
    return "COEF"


def main():
    con = sqlite3.connect(DB)
    raw = list(con.execute(
        "select series, book, rec_id, name, descr, coef from std_conv"))
    seen = set()
    uniq = []
    for r in raw:
        key = (r[0], r[1], r[2], r[4], r[5])
        if key in seen:
            continue
        seen.add(key)
        uniq.append(r)

    rules, acts = [], []
    by_series, by_type, by_obj, by_op = (Counter() for _ in range(4))
    by_status = Counter()
    examples = defaultdict(list)
    for i, (series, book, rec_id, name, descr, coef) in enumerate(uniq):
        descr = descr or ""
        actions, condition = parse_actions(descr)
        rtype = rule_type(condition, actions)
        by_series[series] += 1
        by_type[rtype] += 1
        for a in actions:
            by_obj[a["object"]] += 1
            by_op[a["op"]] += 1
        status = "结构化"
        if not actions:
            status = "需人工录入(无可解析动作)"
        elif any(a["op"] is None for a in actions):
            status = "需人工录入(动作不明)"
        by_status[status] += 1
        rule_id = "R%05d" % (i + 1)
        rules.append({
            "rule_id": rule_id, "series": series, "book": book, "rec_id": rec_id,
            "name": name or "", "descr_original": descr,
            "condition": condition, "conv_type": rtype,
            "action_count": len(actions),
            "coef_field": "" if coef is None else coef,
            "status": status,
            "rule_source": "gld.sqlite.std_conv/series=%s/book=%s/rec_id=%s"
                           % (series, book, rec_id),
        })
        for j, a in enumerate(actions):
            acts.append({"rule_id": rule_id, "seq": j + 1,
                         "object": a["object"], "code": a["code"],
                         "op": a["op"], "value": a["value"]})
        if len(examples[(rtype, status)]) < 3:
            examples[(rtype, status)].append((descr, condition, actions))

    with open(OUT_RULE, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rules[0].keys()))
        w.writeheader()
        w.writerows(rules)
    with open(OUT_ACT, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(acts[0].keys()))
        w.writeheader()
        w.writerows(acts)

    stats = {"raw_rows": len(raw), "unique_rules": len(uniq),
             "action_rows": len(acts),
             "by_series": dict(by_series), "by_type": dict(by_type),
             "by_object": dict(by_obj), "by_op": dict(by_op),
             "by_status": dict(by_status)}
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)

    with open(OUT_MD, "w", encoding="utf-8") as f:
        f.write("# 标准换算规则结构化结果（gld.sqlite.std_conv，v2 两级解析）\n\n")
        f.write("脚本 `tools\\engine\\parse_std_conv.py`；规则 `out\\conversion_rule.csv`、"
                "动作 `out\\conversion_action.csv`。\n\n")
        f.write("- 原始 %d 行 → 去重后 **%d 条规则**、**%d 个动作**\n"
                "  （原始行重复是因为同一条规则按每个适用子目各挂一行）\n\n"
                % (len(raw), len(uniq), len(acts)))
        for title, cnt in (("按序列", by_series), ("按类型", by_type),
                           ("按作用对象(动作级)", by_obj), ("按操作", by_op),
                           ("按状态", by_status)):
            f.write("## %s\n\n| 项 | 条数 |\n|---|---|\n" % title)
            for k, v in cnt.most_common():
                f.write("| %s | %d |\n" % (k, v))
            f.write("\n")
        f.write("## 样例（每类 3 条）\n")
        for (rtype, status), recs in sorted(examples.items()):
            f.write("\n### %s / %s\n\n" % (rtype, status))
            for descr, condition, actions in recs:
                act = "; ".join("%s%s %s=%s" % (a["object"],
                                                "[%s]" % a["code"] if a["code"] else "",
                                                a["op"], a["value"]) for a in actions)
                f.write("- 原文：`%s`\n  - 条件：%s\n  - 动作：%s\n"
                        % (descr, condition, act or "（无）"))
    print("RULES=%d ACTIONS=%d" % (len(rules), len(acts)))
    print("BY_TYPE=%s" % dict(by_type))
    print("BY_OBJ=%s" % dict(by_obj))
    print("BY_OP=%s" % dict(by_op))
    print("BY_STATUS=%s" % dict(by_status))
    print("OUT=%s" % OUT_RULE)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
