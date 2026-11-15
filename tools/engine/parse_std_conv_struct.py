# -*- coding: utf-8 -*-
"""从 gld.sqlite.std_conv_struct（7,366 条，取代已作废的 std_conv）抽取换算规则与覆盖统计。

注意：旧表 std_conv（12,957 行）是抽取器滑窗重复（同一记录最多重复 359 次），已作废；
本脚本只读 std_conv_struct / conv_coverage / material_alias / boq_norm_map。

换算三源（方案 §8.2 + Chief 2026-11-07 更正）：
  源① std_conv_struct 系数换算：target='人工'，共 7,059 条
  源② 材料族替换：material_alias 同名多编码（7,694 组）+ 单价联动；配比组成拿不到（加密）
  源③ 厚度/运距调整：同类子目替换或按步长（标准换算里 target 含「含量」的 304 条可作参考）

输出：
  out\\conversion_rule_struct.csv   7,366 条结构化规则
  out\\conversion_coverage.md       覆盖率（按册）+ 三源分布 + 资料边界
  out\\conversion_coverage.json
"""

import csv
import json
import os
import re
import sqlite3
from collections import Counter

DB = r"D:\dsh\计价软件\out\gld.sqlite"
OUT_CSV = r"D:\dsh\计价软件\out\conversion_rule_struct.csv"
OUT_MD = r"D:\dsh\计价软件\out\conversion_coverage.md"
OUT_JSON = r"D:\dsh\计价软件\out\conversion_coverage.json"

NUM = r"(\d+(?:\.\d+)?)"


def classify(target):
    t = target or ""
    if "材料" in t:
        return "MATERIAL_QTY"
    if "含量" in t:
        return "QTY_COEF"
    if t == "人工":
        return "LABOR_COEF"
    return "OTHER"


def main():
    con = sqlite3.connect(DB)
    cur = con.cursor()
    rows = list(cur.execute(
        "select series, book, file, rec_id, byte_off, sid, base_name, conv_name, "
        "target, coef from std_conv_struct"))
    out, by_series, by_kind = [], Counter(), Counter()
    for series, book, file, rec_id, off, sid, base, conv, target, coef in rows:
        kind = classify(target)
        by_series[series] += 1
        by_kind[kind] += 1
        # 条件 = conv_name 去掉动作片段
        cond = re.sub(r"\s*(?:人工|材料\[[^\]]+\]|机械\[[^\]]+\])\s*"
                      r"(?:含量\s*\*\s*" + NUM + r"|\*\s*" + NUM + r"|换为\s*\[[^\]]+\])",
                      "", conv or "").strip(" ，,")
        out.append({
            "series": series, "book": book, "file": file, "rec_id": rec_id,
            "byte_off": off, "sid": sid, "base_name": base or "",
            "conv_name": conv or "", "condition": cond,
            "action_object": target or "", "action_kind": kind,
            "coef": coef,
            "rule_source": "%s/%s rec_id=%s off=%s sid=%s" % (book, file, rec_id, off, sid),
        })
    with open(OUT_CSV, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0].keys()))
        w.writeheader()
        w.writerows(out)

    coverage = []
    norm_total = conv_total = 0
    for series, book, nu, wc, rate, sid in cur.execute(
            "select series, book, norm_unique, with_conv, conv_rate_pct, sid_count "
            "from conv_coverage order by norm_unique desc"):
        coverage.append({"series": series, "book": book, "norm_unique": nu,
                         "with_conv": wc, "conv_rate_pct": rate, "sid_count": sid})
        norm_total += nu or 0
        conv_total += wc or 0

    alias = list(cur.execute(
        "select count(*), sum(n_codes) from material_alias"))[0]
    alias_top = list(cur.execute(
        "select name, n_codes from material_alias order by n_codes desc limit 10"))
    mix = list(cur.execute("select count(*) from mix_material"))[0][0]
    mix_status = list(cur.execute(
        "select status, count(*) from mix_material group by status"))
    boq_map = list(cur.execute(
        "select count(*), count(distinct boq_code) from boq_norm_map"))[0]
    boq_manual = list(cur.execute(
        "select need_manual, count(*) from boq_norm_map group by need_manual"))
    bq_rule_n = list(cur.execute("select count(*) from bq_rule"))[0][0]

    stats = {
        "std_conv_struct_rows": len(rows),
        "by_series": dict(by_series),
        "by_action_kind": dict(by_kind),
        "coverage": {"norm_unique_total": norm_total, "with_conv_total": conv_total,
                     "overall_pct": round(conv_total * 100.0 / norm_total, 2)},
        "material_alias": {"groups": alias[0], "codes": alias[1],
                           "top": [{"name": n, "n_codes": c} for n, c in alias_top]},
        "mix_material": {"rows": mix, "by_status": dict(mix_status)},
        "boq_norm_map": {"rows": boq_map[0], "distinct_boq": boq_map[1],
                         "need_manual": dict(boq_manual)},
        "bq_rule_rows": bq_rule_n,
    }
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)

    with open(OUT_MD, "w", encoding="utf-8") as f:
        f.write("# 换算覆盖率与三源资料边界（gld.sqlite）\n\n")
        f.write("脚本 `tools\\engine\\parse_std_conv_struct.py`；规则 `out\\conversion_rule_struct.csv`。\n\n")
        f.write("> **表已更正**：旧 `std_conv` 12,957 行是抽取器滑窗重复（同一记录最多重复 359 次），"
                "**已作废**；现行 `std_conv_struct` = **%d 条**。\n\n" % len(rows))
        f.write("## 三源分布\n\n| 源 | 判据 | 条数 |\n|---|---|---|\n")
        f.write("| 源① 系数换算 | target='人工'，coef 为系数 | %d |\n" % by_kind["LABOR_COEF"])
        f.write("| 源③参考 含量调整 | target 含「含量」 | %d |\n" % (by_kind["QTY_COEF"] + by_kind["MATERIAL_QTY"]))
        f.write("| 其他 | — | %d |\n\n" % by_kind["OTHER"])
        f.write("按序列：\n\n| 序列 | 条数 |\n|---|---|\n")
        for k, v in by_series.most_common():
            f.write("| %s | %d |\n" % (k, v))
        f.write("\n## 换算覆盖率（按册，conv_coverage）\n\n")
        f.write("| 序列 | 定额册 | 唯一子目 | 有换算 | 覆盖率% |\n|---|---|---|---|---|\n")
        for c in coverage:
            f.write("| %s | %s | %d | %d | %s |\n" % (
                c["series"], c["book"], c["norm_unique"], c["with_conv"], c["conv_rate_pct"]))
        f.write("\n**合计：%d / %d 唯一子目 = %.2f%%**\n\n"
                % (conv_total, norm_total, conv_total * 100.0 / norm_total))
        f.write("## 源② 材料族替换（material_alias）\n\n")
        f.write("- 组数 **%d**，编码 **%d** 个（同名多编码 = 规格/产地不同）\n"
                % (alias[0], alias[1]))
        f.write("- 编码数最多的族：\n\n| 名称 | 编码数 |\n|---|---|\n")
        for n, c in alias_top:
            f.write("| %s | %d |\n" % (n, c))
        f.write("\n## 资料边界（不能猜的）\n\n")
        f.write("- **配比组成拿不到**：在加密的 `.datEx` / `基本数据.GSP` 里 → "
                "`mix_material` %d 行全部标「%s」；\n" % (mix, "/".join(s for s, _ in mix_status)))
        f.write("- **清单→定额无官方映射**：`bq_rule` %d 行只有「清单↔算量构件 + 工程量表达式」，"
                "不是组价映射；`boq_norm_map` 只有 %d 行候选（覆盖 %d 条清单），**全部需人工确认**；\n"
                % (bq_rule_n, boq_map[0], boq_map[1]))
        f.write("- 因此组价必须「候选推荐 + 人工确认 + 落库留痕」，不做「自动组价」承诺。\n")
    print("RULES=%d" % len(rows))
    print("BY_KIND=%s" % dict(by_kind))
    print("COVERAGE=%d/%d=%.2f%%" % (conv_total, norm_total, conv_total * 100.0 / norm_total))
    print("ALIAS groups=%d codes=%d" % (alias[0], alias[1]))
    print("OUT=%s" % OUT_MD)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
