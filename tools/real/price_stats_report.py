# -*- coding: utf-8 -*-
"""量价交叉验证报告（G6）：对真实审核书批量跑 price_stats，出 Markdown + JSON。

用法：
    python tools\\real\\price_stats_report.py [目录或文件 ...]
    （缺省 = samples\\白改黑 下全部 xlsx）

输出：
    out\\real\\价量统计_13本.md    人读报告
    out\\real\\价量统计_13本.json  机器读明细
退出码：0 = 完成（结论一律「疑似」，不代表项目无问题）；2 = 无可用素材。
"""
import glob
import importlib.util
import json
import os
import sys

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ENG = os.path.join(WS, "tools", "engine")
sys.path.insert(0, ENG)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import price_stats as ps  # noqa: E402


def _load_boq():
    spec = importlib.util.spec_from_file_location("boq_xlsx", os.path.join(ENG, "boq_xlsx.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


DEFAULT_ROOT = os.path.join(WS, "samples", "白改黑", "高新区航空小镇基础设施一期工程（结算审核）",
                            "白改黑道路及梧桐大道附属")


def collect(args):
    files = []
    for p in args:
        if os.path.isdir(p):
            files.extend(sorted(glob.glob(os.path.join(p, "**", "*.xlsx"), recursive=True)))
        elif os.path.isfile(p):
            files.append(p)
    if not args:
        files = sorted(glob.glob(os.path.join(DEFAULT_ROOT, "**", "*.xlsx"), recursive=True))
    return [f for f in files if not os.path.basename(f).startswith("~$")]


def main(argv):
    bx = _load_boq()
    files = collect(argv[1:])
    if not files:
        print("无可用素材")
        return 2

    allres = {}
    for p in files:
        try:
            r = bx.parse(p)
        except Exception as e:  # noqa: BLE001
            print("解析失败 %s: %r" % (os.path.basename(p), e))
            continue
        rows = [x for x in r["boq"] if x.get("kind") == "清单-分部分项"]
        if not rows:
            continue
        allres[os.path.basename(p)] = ps.analyze(rows)

    if not allres:
        print("无清单行可分析")
        return 2

    out_dir = os.path.join(WS, "out", "real")
    os.makedirs(out_dir, exist_ok=True)
    tag = "%d本" % len(allres) if len(allres) == 13 else "%d本" % len(allres)
    jp = os.path.join(out_dir, "价量统计_%s.json" % tag)
    mp = os.path.join(out_dir, "价量统计_%s.md" % tag)
    with open(jp, "w", encoding="utf-8") as f:
        json.dump(allres, f, ensure_ascii=False, indent=1)

    L = []
    L.append("# 量价交叉验证报告（%d 本）" % len(allres))
    L.append("")
    L.append("- 生成：`python tools\\real\\price_stats_report.py`　机器读明细：`%s`" % os.path.basename(jp))
    L.append("- **纪律**：本报告所有结论均为「疑似」，不构成定性、不改价、不估算；")
    L.append("  含量指标（kg/m² 等）在市政道路缺建筑面积，一律「不适用」，不硬套房建区间。")
    L.append("")
    L.append("## 一、逐本汇总")
    L.append("")
    L.append("| 文件 | 清单行 | 分部分项合计 | 前20%项占比 | 最大单项占比 | CV超标组 | 离群项 | 疑似条数 |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|")
    for k, v in allres.items():
        c = v["concentration"]
        L.append("| %s | %d | %s | %.2f%% | %.2f%% | %d/%d | %d | %d |" % (
            k, v["rows"], v["total"], (c["top_n_ratio"] or 0) * 100,
            (c["max_item_ratio"] or 0) * 100,
            sum(1 for g in v["cv_groups"] if g["flag"]), len(v["cv_groups"]),
            len(v["outliers"]), len(v["flags"])))
    L.append("")
    L.append("> 口径：占比分母 = **分部分项工程费合计**（不含措施、其他、规费、税金）。")
    L.append("> 「前 20% 项」按清单行数取相对比例（至少 3 项）：上游 TOP20 阈值是按数百项的")
    L.append("> 大型房建清单写的，市政单本仅 24–56 行，直接用绝对 TOP20 会覆盖全表（实测 13 本全 >91%），")
    L.append("> 等于没有信号。")

    L.append("")
    L.append("## 二、全库同类项单价离散（CV > 30%）")
    L.append("")
    seen = {}
    for k, v in allres.items():
        for g in v["cv_groups"]:
            if not g["flag"]:
                continue
            key = (g["name"], g["unit"])
            prev = seen.get(key)
            item = {"name": g["name"], "unit": g["unit"], "n": g["n"], "cv": g["cv"],
                    "min": g["min"], "max": g["max"], "ratio": g.get("ratio_max_min"),
                    "books": 1, "features": g["features"]}
            if prev:
                item["books"] = prev["books"] + 1
                item["cv"] = max(prev["cv"], g["cv"])
                item["ratio"] = max(prev.get("ratio") or 0, g.get("ratio") or 0) or None
            seen[key] = item
    if seen:
        L.append("| 同类项 | 单位 | 样本 | 最高CV | 单价区间 | 最高/最低 | 出现本数 |")
        L.append("|---|---|---:|---:|---|---:|---:|")
        for it in sorted(seen.values(), key=lambda x: -x["cv"]):
            L.append("| %s | %s | %d | %.1f%% | %.2f–%.2f | %s | %d |" % (
                it["name"], it["unit"], it["n"], it["cv"] * 100, it["min"], it["max"],
                ("%.2f×" % it["ratio"]) if it.get("ratio") else "-", it["books"]))
    else:
        L.append("无。")

    L.append("")
    L.append("## 三、已人工回原表核验的样本（写清结论，不含糊）")
    L.append("")
    L.append("### 3.1 真信号：合盛路「安砌侧(平、缘)石」同名单价差 8.18 倍")
    L.append("")
    L.append("| 编码 | 特征 | 单位 | 单价 |")
    L.append("|---|---|---|---:|")
    L.append("| 040204004001 | A型花岗岩侧石，12.5*30*70cm | m | 88.70 |")
    L.append("| 040204004002 | Ⅰ型花岗岩平石，30*9*70cm | m | 64.72 |")
    L.append("| 040204004003 | Ⅱ型花岗岩平石，12.5*20*70cm | m | 63.39 |")
    L.append("| 040204004004 | **C15细石混凝土护脚** | m | **518.80** |")
    L.append("")
    L.append("**判断**：前三条是同类石材（63–89 元/m），第四条是混凝土护脚，却挂在「安砌侧（平、缘）石」清单项下，")
    L.append("单价高出 8.18 倍。**属名称与项目特征不符的可疑套项**，建议要求编制单位说明 040204004004 的组价依据。")
    L.append("按纪律仍只写「疑似」，不直接改价、不认定错项。")
    L.append("")
    L.append("### 3.2 误报：合盛路「拆除基层」CV=35.5% 由层厚解释")
    L.append("")
    L.append("| 编码 | 特征 | 单价 |")
    L.append("|---|---|---:|")
    L.append("| 041001003001 | 破碎现状 **30cm** 厚基层 | 10.94 |")
    L.append("| 041001003002 | 拆除 **15cm** 厚碎石底层 | 4.97 |")
    L.append("| 041001003003 | 拆除 **15cm** 厚混凝土底层 | 5.47 |")
    L.append("")
    L.append("**判断**：10.94 ≈ 2×5.47，与 30cm/15cm 的层厚关系相符，属**特征差异已体现在单价中**，")
    L.append("CV 超标为机械规则所致，**不构成问题**。这条保留在报告里，正是要用来说明「CV 超标 ≠ 有问题」。")

    L.append("")
    L.append("## 四、尚未做的（明确写出来，不含糊）")
    L.append("")
    L.append("- **含量指标**（钢筋 kg/m²、混凝土 m³/m²、模板 m²/m²）：缺建筑面积，市政道路也不适用房建区间，本期**不适用**。")
    L.append("- **单方造价**：同上，缺建筑面积。")
    L.append("- **横向同类项目比价**：需多个同类工程作基准，本期只有 13 本同一项目，**不成立**。")
    L.append("- CV 超标不等于套错，须逐条看特征；本报告只负责把可疑项挑出来，**定性留给人工**。")

    with open(mp, "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")

    print("落盘 %s (%d B)" % (mp, os.path.getsize(mp)))
    print("落盘 %s (%d B)" % (jp, os.path.getsize(jp)))
    tot = sum(len(v["flags"]) for v in allres.values())
    print("RESULT=DONE 本数=%d 疑似合计=%d" % (len(allres), tot))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
