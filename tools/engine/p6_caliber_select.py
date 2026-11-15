# -*- coding: utf-8 -*-
"""P6：85 个真实工程 → 口径包自动选择表。

输入：samples\\GBQ样本\\_analysis\\工程元数据.csv（清单轴=注释清单规范；定额轴=注释定额库；GBQ6 用 [BidTemplate] 的 ClassificationID 兜底）
      out\\engine\\jx_v2.sqlite（boq_standard / quota_book / caliber_profile）
输出：out\\engine\\P6_口径包选择表.csv、P6_口径包选择统计.json、P6-口径包选择说明.md

判定：候选口径包 = 清单标准一致 且 定额册在 quota_scope 内；
0 个=未匹配、1 个=唯一、>1=多选；另有阻断项（计税/所在地/定额册待核实、口径包名与定额序列不符）。
"""
import csv
import json
import os
import sqlite3
import sys
from collections import Counter, OrderedDict

ROOT = r"D:\dsh\计价软件"
META = os.path.join(ROOT, "samples", "GBQ样本", "_analysis", "工程元数据.csv")
DB = os.path.join(ROOT, "out", "engine", "jx_v2.sqlite")
OUT = os.path.join(ROOT, "out", "engine")

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def main():
    con = sqlite3.connect("file:%s?mode=ro" % DB.replace("\\", "/"), uri=True)
    con.row_factory = sqlite3.Row
    boqs = [dict(r) for r in con.execute("select * from boq_standard")]
    books = [dict(r) for r in con.execute("select * from quota_book")]
    profiles = [dict(r) for r in con.execute("select * from caliber_profile")]
    for p in profiles:
        try:
            p["scope"] = json.loads(p["quota_scope"] or "[]")
        except Exception:
            p["scope"] = []
    book_by_name = {b["book"]: b for b in books}
    boq_by_code = {b["code"]: b for b in boqs}

    def norm(s):
        return (s or "").replace("（", "(").replace("）", ")").strip()

    book_by_norm = {norm(b["book"]): b for b in books}
    rows = list(csv.DictReader(open(META, encoding="utf-8-sig")))
    out_rows, stats = [], {"total": len(rows), "unique": 0, "unmatched": 0, "multi": 0,
                           "by_pair": Counter(), "by_block": Counter(),
                           "unmatched_list": [], "multi_list": []}
    for r in rows:
        fn = r["文件"]
        bq_text = (r.get("注释清单规范") or "").strip()
        qb_text = (r.get("注释定额库") or "").strip()
        cls = (r.get("ClassificationID") or "").strip()
        tax = (r.get("TaxMethod") or "").strip()

        # ---- 清单轴 ----
        if "2013" in bq_text:
            bq_axis, bq_id, bq_why = "2013", 1, "注释清单规范含 2013"
        elif "2024" in bq_text or "24规范" in bq_text:
            bq_axis, bq_id, bq_why = "2024", 2, "注释清单规范含 2024"
        elif cls and "清单规范" in cls:
            bq_axis, bq_id, bq_why = "2013", 1, "GBQ6 [BidTemplate] ClassificationID=" + cls
        else:
            bq_axis, bq_id, bq_why = "待核实", None, "注释清单规范为空且无 [BidTemplate] 线索"

        # ---- 定额轴 ----
        book = book_by_name.get(qb_text) or book_by_norm.get(norm(qb_text))
        if book is not None:
            series, book_name, book_id, ndb = book["series"], book["book"], book["id"], book["NormDBSerialID"]
            qb_why = "注释定额库精确匹配 quota_book#%s" % book_id
        elif not qb_text and (cls == "JiangXi2017" or (r["格式"] == "GBQ6" and "清单规范" in cls)):
            series, book_name, book_id, ndb = "江西2017序列定额", "（册待核实）", None, None
            qb_why = ("GBQ6 单位工程节 [N]=JiangXi2017（01 §25：49 段，与 GBQ_N.GSP 一一对应）；"
                      "序列可判、具体册明文层找不到")
        else:
            series, book_name, book_id, ndb = "待核实", "（待核实）", None, None
            qb_why = "注释定额库为空或无法映射"

        # ---- 候选口径包 ----
        cands = []
        for p in profiles:
            if bq_id is not None and p["boq_standard_id"] != bq_id:
                continue
            if book_id is not None:
                if book_id not in p["scope"]:
                    continue
            else:
                # 册未核实：只要同一序列里有册落在 scope 内就算候选
                same = [b["id"] for b in books if b["series"] == series]
                if not (set(same) & set(p["scope"])):
                    continue
            cands.append(p)

        blocks = []
        if bq_axis == "待核实":
            blocks.append("清单轴待核实")
        if book_id is None:
            blocks.append("定额册待核实")
        if tax in ("", "0"):
            blocks.append("计税方式待核实（GBQ4 TaxMethod 空）")
        else:
            tax_name = "一般计税" if tax in ("1", "增值税", "一般计税法") else "简易计税"
            for p in cands:
                if p["tax_method"] and p["tax_method"] != tax_name:
                    blocks.append("计税方式与口径包冲突")
                    break
        blocks.append("纳税人所在地待核实（元数据无工程所在地）")
        # 口径包名里的序列 vs 实际定额序列
        for p in cands:
            nm = p["name"]
            if "2017序列" in nm and "2017" not in series:
                blocks.append("口径包名(2017序列)≠定额序列(%s)；quota_scope 却覆盖全部 Glodon 册" % series)
                break
            if "2004序列" in nm and "2004" not in series:
                blocks.append("口径包名(2004序列)≠定额序列(%s)" % series)
                break

        if len(cands) == 0:
            verdict = "未匹配"
            stats["unmatched"] += 1
            stats["unmatched_list"].append(fn)
        elif len(cands) > 1:
            verdict = "多选"
            stats["multi"] += 1
            stats["multi_list"].append(fn)
        else:
            verdict = "唯一"
            stats["unique"] += 1
        for b in blocks:
            stats["by_block"][b] += 1
        stats["by_pair"]["%s清单 + %s" % (bq_axis, series)] += 1

        suggest = []
        if any("定额册待核实" in b for b in blocks):
            suggest.append("核 [N] 对应定额册")
        if any("口径包名" in b for b in blocks):
            suggest.append("补注册「13清单+%s」口径包并收紧 quota_scope" % series)
        if any("计税方式待核实" in b for b in blocks):
            suggest.append("按合同判计税方式")
        if any("纳税人所在地" in b for b in blocks):
            suggest.append("补工程所在地")

        out_rows.append(OrderedDict([
            ("文件", fn), ("格式", r["格式"]), ("Version", r["Version"]),
            ("清单轴", bq_axis), ("清单库ID", bq_id or ""),
            ("定额序列", series), ("定额册", book_name), ("定额库ID", ndb or book_id or ""),
            ("口径包候选", " | ".join(p["code"] for p in cands) or "（无）"),
            ("判定", verdict),
            ("阻断项", "；".join(dict.fromkeys(blocks))),
            ("建议动作", "；".join(dict.fromkeys(suggest))),
            ("依据-清单", bq_why), ("依据-定额", qb_why),
            ("原始ClassificationID", cls),
        ]))

    os.makedirs(OUT, exist_ok=True)
    fp = os.path.join(OUT, "P6_口径包选择表.csv")
    with open(fp, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out_rows[0].keys()))
        w.writeheader()
        w.writerows(out_rows)

    stats_out = {
        "total": stats["total"], "判定分布": {"唯一": stats["unique"],
                                            "未匹配": stats["unmatched"],
                                            "多选": stats["multi"]},
        "按口径对分布": dict(stats["by_pair"]),
        "阻断项分布": dict(stats["by_block"]),
        "未匹配清单": stats["unmatched_list"],
        "多选清单": stats["multi_list"],
        "口径包注册表": [{"code": p["code"], "name": p["name"],
                         "boq_standard_id": p["boq_standard_id"],
                         "quota_scope_len": len(p["scope"]),
                         "tax_method": p["tax_method"]} for p in profiles],
        "复现": "python tools\\engine\\p6_caliber_select.py",
    }
    jp = os.path.join(OUT, "P6_口径包选择统计.json")
    with open(jp, "w", encoding="utf-8") as f:
        json.dump(stats_out, f, ensure_ascii=False, indent=1)

    # 说明文档
    pairs = "\n".join("| %s | %d |" % (k, v) for k, v in stats["by_pair"].most_common())
    blocks = "\n".join("| %s | %d |" % (k, v) for k, v in stats["by_block"].most_common())
    md = """# P6 口径包自动选择（85 个真实工程）

复现：`python tools\\engine\\p6_caliber_select.py`
产物：`out\\engine\\P6_口径包选择表.csv`（逐工程）、`P6_口径包选择统计.json`

## 判定汇总

| 判定 | 工程数 |
|---|---|
| 唯一 | %d |
| 未匹配 | %d |
| 多选 | %d |

## 按口径对分布（清单轴 + 定额序列）

| 口径对 | 工程数 |
|---|---|
%s

## 阻断项（每条工程可命中多项）

| 阻断项 | 工程数 |
|---|---|
%s

## 关键结论

1. **清单轴 85/85 可判**：80 个 GBQ4 注释清单规范=《工程量清单项目计量规范(2013-江西)》；5 个 GBQ6 注释为空，用 `[BidTemplate]` ClassificationID=`江西13清单规范XML3.3标准` 兜底 → 全部 2013。
2. **定额轴**：建筑装饰 2004 **50**、市政 2006 **23**、市政 2017 **4**、房建 2017 **3**；5 个 GBQ6 只有序列代号 `JiangXi2017`，**具体册待核实**。
3. **口径包注册表只有 3 个，且 `quota_scope` 覆盖全部 20 册 Glodon 定额**，名字却写「江西2017序列定额」→ 2004/2006 序列工程会被「表面唯一匹配」到名不副实的包（已在阻断项标出）。
4. **建议**：按真实分布补注册两个口径包——「13清单+2004序列」「13清单+2006序列」；并把现有 `JX-GD-2013-2017-…` 的 `quota_scope` 收紧到 2017 序列册，否则选择器永远选不出错、但也永远选不对。
""" % (stats["unique"], stats["unmatched"], stats["multi"], pairs, blocks)
    mp = os.path.join(OUT, "P6-口径包选择说明.md")
    with open(mp, "w", encoding="utf-8") as f:
        f.write(md)
    print("CSV=%s\nJSON=%s\nMD=%s" % (fp, jp, mp))
    print("判定: 唯一=%d 未匹配=%d 多选=%d" % (stats["unique"], stats["unmatched"], stats["multi"]))
    print("按口径对:", dict(stats["by_pair"]))
    top = Counter(stats["by_block"]).most_common(6)
    print("阻断 TOP:", top)


if __name__ == "__main__":
    main()
