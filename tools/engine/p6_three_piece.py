# -*- coding: utf-8 -*-
"""P6-2：85 个真实工程 → 「清单标准 ＋ 定额序列 ＋ 费用程序」三件套。

输入：out\\engine\\P6_口径包选择表.csv（清单轴/定额序列/定额册/口径包候选，上一轮产出）
      samples\\GBQ样本\\_analysis\\工程元数据.csv（专业、TaxMethod）
      tools\\engine\\fee_registry.py（按序列分派的取费程序注册表）
输出：out\\engine\\P6_工程三件套.csv、P6_工程三件套统计.json、P6-工程三件套说明.md

判定：唯一=能直接选出 1 套费用程序；多选=候选 >1（如计税待核实）；未匹配=缺程序集/专业待核。
纪律：缺哪套序列的费用程序就报缺，**禁止回退到 2017 费率**。
"""
import csv
import json
import os
import sys
from collections import Counter, OrderedDict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import fee_registry as FR  # noqa: E402

ROOT = r"D:\dsh\计价软件"
P6CSV = os.path.join(ROOT, "out", "engine", "P6_口径包选择表.csv")
META = os.path.join(ROOT, "samples", "GBQ样本", "_analysis", "工程元数据.csv")
OUT = os.path.join(ROOT, "out", "engine")

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def main():
    p6 = list(csv.DictReader(open(P6CSV, encoding="utf-8-sig")))
    meta = {r["文件"]: r for r in csv.DictReader(open(META, encoding="utf-8-sig"))}
    rows_out = []
    st = {"total": 0, "唯一": 0, "多选": 0, "未匹配": 0,
          "by_series": Counter(), "by_reason": Counter(), "by_verdict_series": Counter(),
          "by_family": Counter(), "by_taxstate": Counter(),
          "未匹配清单": [], "多选清单": []}
    for r in p6:
        fn = r["文件"]
        m = meta.get(fn, {})
        series = r["定额序列"]
        specialty = (m.get("注释专业") or "").strip()
        # GBQ4：TaxMethod 常为空，真值在归档注释「注释计税方式」（一般计税法 7 个）；GBQ6 用 TaxMethod=1
        tax_raw = (m.get("TaxMethod") or "").strip() or (m.get("注释计税方式") or "").strip()
        verdict, cands, reason = FR.candidates(series, specialty, tax_raw, FR.PRICING_CLEAR)
        # 两条独立轴：程序族定位（费用文件名去计税版本）／计税状态
        fams = {c["basename"] for c in cands}
        family = "缺" if not cands else ("唯一" if len(fams) == 1 else "多选")
        tax_state = "待核" if FR.TAX_ALIAS.get(tax_raw, tax_raw) == "待核实" else "已定"
        st["total"] += 1
        st[verdict] += 1
        st["by_family"][family] += 1
        st["by_taxstate"][tax_state] += 1
        st["by_series"]["%s / %s" % (r["清单轴"], series)] += 1
        st["by_verdict_series"]["%s ∈ %s" % (verdict, series)] += 1
        if reason:
            st["by_reason"][reason] += 1
        if verdict == "未匹配":
            st["未匹配清单"].append(fn)
        if verdict == "多选":
            st["多选清单"].append(fn)
        blocks = []
        if verdict == "未匹配":
            blocks.append(reason or "无候选")
        if not specialty:
            blocks.append("专业待核实（GBQ6 无归档注释，需读 [N]/单位工程）")
        if tax_state == "待核":
            blocks.append("计税方式待核实（注释只写「增值税」，一般/简易判不了；需反算或合同）")
        if family == "唯一" and verdict == "多选":
            blocks.append("程序族已唯一，仅计税版本未定（一般/简易各一版）")
        rows_out.append(OrderedDict([
            ("文件", fn), ("格式", r["格式"]),
            ("①清单标准", "%s（库ID %s）" % (r["清单轴"], r["清单库ID"])),
            ("②定额序列", series), ("定额册", r["定额册"]), ("定额库ID", r["定额库ID"]),
            ("专业", specialty or "（待核实）"),
            ("计税方式", FR.TAX_ALIAS.get(tax_raw, tax_raw)),
            ("计税依据", ("TaxMethod=" if (m.get("TaxMethod") or "").strip() else "注释计税方式=")
             + (tax_raw or "（空）")),
            ("③费用程序候选", " | ".join(c["path"] for c in cands) or "（无）"),
            ("候选数", len(cands)),
            ("程序族定位", family), ("计税状态", tax_state),
            ("判定", verdict), ("原因", reason),
            ("阻断项", "；".join(dict.fromkeys(blocks))),
            ("口径包候选", r["口径包候选"]),
        ]))

    fp = os.path.join(OUT, "P6_工程三件套.csv")
    with open(fp, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows_out[0].keys()))
        w.writeheader()
        w.writerows(rows_out)

    registry = [{"series": e["series"],
                 "status": FR.load_set(e["series"])["status"],
                 "note": e["note"],
                 "file_exists": bool(e["csv"] and os.path.exists(e["csv"]))}
                for e in FR.REGISTRY]
    stats = {
        "total": st["total"],
        "判定分布": {"唯一": st["唯一"], "多选": st["多选"], "未匹配": st["未匹配"]},
        "程序族定位": dict(st["by_family"]),
        "计税状态": dict(st["by_taxstate"]),
        "按序列判定": dict(st["by_verdict_series"]),
        "按口径对": dict(st["by_series"]),
        "原因分布": dict(st["by_reason"]),
        "未匹配清单": st["未匹配清单"],
        "多选清单": st["多选清单"],
        "费用程序注册表": registry,
        "口径包→序列解析": [FR.resolve_for_profile(p)
                            for p in ("JX-GD-2013-2017-一般计税-市区",
                                      "JX-GD-2024-2017-一般计税-市区",
                                      "SJMS-08-0406-一般计税-市区")],
        "复现": "python tools\\engine\\p6_three_piece.py",
    }
    jp = os.path.join(OUT, "P6_工程三件套统计.json")
    with open(jp, "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=1)

    reasons = "\n".join("| %s | %d |" % (k, v) for k, v in st["by_reason"].most_common())
    pairs = "\n".join("| %s | %d |" % (k, v) for k, v in st["by_series"].most_common())
    fam = "\n".join("| %s | %d |" % (k, v) for k, v in st["by_family"].most_common())
    tax = "\n".join("| %s | %d |" % (k, v) for k, v in st["by_taxstate"].most_common())
    md = """# P6 工程三件套：清单标准 ＋ 定额序列 ＋ 费用程序

复现：`python tools\\engine\\p6_three_piece.py`；费率分派表：`tools\\engine\\fee_registry.py`
产物：`out\\engine\\P6_工程三件套.csv`（85 行）、`P6_工程三件套统计.json`

## 判定（严格 = 候选文件恰好 1 个）

| 判定 | 工程数 |
|---|---|
| 唯一 | %d |
| 多选 | %d |
| 未匹配 | %d |

## 程序族定位（按费用文件名，去掉计税版本；代表「专业程序已定位」）

| 程序族定位 | 工程数 |
|---|---|
%s

## 计税状态

| 计税状态 | 工程数 |
|---|---|
%s

## 按口径对

| 口径对 | 工程数 |
|---|---|
%s

## 原因分布

| 原因 | 工程数 |
|---|---|
%s

## 费率分派注册表（按定额序列，禁止跨序列回退）

| 定额序列 | 状态 | 说明 |
|---|---|---|
| 江西2017序列定额 | **已入库** | `out\\取费程序_江西2017.csv`，55 程序 / 912 行；清单计价费用文件 30 个（一般 20＋简易 10） |
| 江西2004序列定额 | **已入库（2026-11-09）** | `out\\取费程序_江西2004.csv`，181 程序 / 3,342 行；清单计价\\费用文件 69 个，其中 2004 路径多一层「13清单04定额」 |
| 江西人防2013序列定额 | 缺失 | 未采集 |
| 江西2001序列定额 | 缺失 | 序列级费率文件 0 个 |
| sjms-04/06定额(待核实) | 缺失 | 非同一套体系，仅跨套对照 |

## 结论

1. **2004 序列 73 个工程已经全部定位到费用程序**：程序族唯一 80（73 个 2004＋7 个 2017），不是选择器问题、也不是缺程序集了。2004 路径结构是 `清单计价__费用文件__一般计税__13清单04定额__建筑装饰工程__建筑工程.ZYFY`，解析器已按「basename 匹配 + 跳过标准层目录」适配。
2. **但 73 个的计税状态仍是「待核」**：注释只写「增值税」，一般/简易判不了（Chief 已确认不得硬判）。所以严格判定是 **唯一 7／多选 73／未匹配 5**——这 73 个不是「专业没对上」，是「同一专业的两个计税版本都在候选里」。
3. **5 个 GBQ6 仍是未匹配**：专业字段空（无归档注释，要读单位工程节 `[N]`）→ 专业待核实。
4. **判定口径要分开读**：`程序族定位=唯一` 的 80 个代表「专业程序已定位」，`计税状态=待核` 的 73 个只差一般/简易二选一。可用「税金 ÷ 税前造价 ≈ 9%%（一般） vs ≈ 3%%（简易）」反算，等 2004 费用程序装进引擎后做，**不得硬判**。
5. **口径包 → 序列解析是歧义**：3 个 `caliber_profile.quota_scope` 都覆盖多序列（现有包更是 [1..20] 全册），所以三件套里的「费用程序」按**工程自己的定额序列**选，不按口径包选。
6. 别把「候选」说成「已选定」：唯一 7 才是「计税+专业+程序」三者都定的；其余 73 缺计税、5 缺专业。
""" % (st["唯一"], st["多选"], st["未匹配"], fam, tax, pairs, reasons)
    mp = os.path.join(OUT, "P6-工程三件套说明.md")
    with open(mp, "w", encoding="utf-8") as f:
        f.write(md)
    print("CSV=%s\nJSON=%s\nMD=%s" % (fp, jp, mp))
    print("判定:", stats["判定分布"])
    print("按口径对:", dict(st["by_series"]))
    print("原因:", dict(st["by_reason"]))
    print("口径包→序列:", [(x["profile"], x["status"], len(x["series"])) for x in stats["口径包→序列解析"]])


if __name__ == "__main__":
    main()
