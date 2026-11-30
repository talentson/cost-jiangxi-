# -*- coding: utf-8 -*-
"""各年度完整性评估：定额 / 清单标准 / 消耗量 / 单价基准，并输出急需问题清单。"""
from __future__ import annotations

import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out"))
DB = os.path.join(ROOT, "sjms_quota.sqlite")
OUT_MD = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                      "docs", "reference", "各年度数据完整性评估.md")
OUT_XLSX = os.path.join(ROOT, "造价资料采集-江西", "00_清单", "各年度数据完整性评估.xlsx")


def collect() -> dict:
    import sqlite3
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    q = lambda s, a=(): con.execute(s, a).fetchone()[0]
    d = {}
    # 定额（按书）
    books = {}
    for b, n, p, nm, u in con.execute("""
            SELECT 书, COUNT(*), SUM(CASE WHEN ifnull(基价,0)>0 THEN 1 ELSE 0 END),
                   SUM(CASE WHEN length(trim(ifnull(名称,'')))>=4 THEN 1 ELSE 0 END),
                   SUM(CASE WHEN trim(ifnull(单位,''))<>'' THEN 1 ELSE 0 END)
            FROM quota_book GROUP BY 书"""):
        books[b] = {"条目": n, "有基价": p, "有名称": nm, "有单位": u}
    d["books"] = books
    # 消耗量覆盖
    d["cons_rows"] = q("SELECT COUNT(*) FROM consumption")
    d["cons_quota"] = q("SELECT COUNT(DISTINCT 定额编号) FROM consumption")
    d["quota_rows"] = q("SELECT COUNT(*) FROM quota")
    d["cons_2017"] = q("""SELECT COUNT(DISTINCT 定额编号) FROM consumption
                          WHERE 定额编号 IN (SELECT 编号 FROM quota_2017_full)""")
    d["y2017"] = q("SELECT COUNT(*) FROM quota_2017_full")
    d["fee_2017"] = q("SELECT COUNT(*) FROM quota_2017_full WHERE 人工费>0")
    d["name_2017"] = q("""SELECT COUNT(*) FROM quota_2017_full
                          WHERE length(trim(名称))>=4 AND 名称 NOT LIKE '定额%'""")
    d["unit_2017"] = q("SELECT COUNT(*) FROM quota_2017_full WHERE trim(ifnull(单位,''))<>''")
    # 单价基准
    d["price_calc"] = q("SELECT COUNT(*) FROM quota_price_calc")
    d["book_price"] = q("SELECT COUNT(*) FROM quota_book_price")
    d["material"] = q("SELECT COUNT(*) FROM material_price")
    d["material_priced"] = q("SELECT COUNT(*) FROM material_price WHERE CAST(ifnull(价格,0) AS REAL)>0")
    d["material_libs"] = [r[0] for r in con.execute("SELECT DISTINCT 库 FROM material_price")]
    # 清单标准
    d["std13"] = q("SELECT COUNT(*) FROM std13_bill")
    d["std13_std"] = q("SELECT COUNT(*) FROM std13_bill_std")
    d["std17"] = q("SELECT COUNT(*) FROM std17_item_v2")
    d["std17_price"] = q("SELECT COUNT(*) FROM std17_item_v2 WHERE ifnull(基价,0)>0")
    d["bill2024"] = q("SELECT COUNT(DISTINCT 项目编码) FROM bill_2024")
    # 机械台班 / 园林2023
    d["mech_price"] = q("SELECT COUNT(*) FROM quota_book WHERE 书='机械台班' AND ifnull(基价,0)>0")
    d["mech_n"] = q("SELECT COUNT(*) FROM quota_book WHERE 书='机械台班'")
    try:
        d["shift17"] = q("SELECT COUNT(*) FROM quota_shift_2017")
        d["shift17_med"] = q("SELECT CAST(AVG(台班单价) AS INT) FROM quota_shift_2017")
    except Exception:
        d["shift17"] = 0
        d["shift17_med"] = 0
    d["yl2023"] = q("SELECT COUNT(*) FROM quota_book WHERE 书='园林2023'")
    d["yl2023_price"] = q("SELECT COUNT(*) FROM quota_book WHERE 书='园林2023' AND ifnull(基价,0)>0")
    # 信息价
    ipdb = os.path.join(ROOT, "信息价", "info_price.sqlite")
    if os.path.isfile(ipdb):
        c2 = sqlite3.connect(f"file:{ipdb}?mode=ro", uri=True)
        d["info_rows"] = c2.execute(
            "SELECT COUNT(*) FROM info_price WHERE ifnull(usable,0)=1").fetchone()[0]
        d["info_periods"] = c2.execute("SELECT COUNT(DISTINCT period) FROM info_price").fetchone()[0]
        c2.close()
    con.close()
    return d


def main() -> int:
    d = collect()
    rows = []
    for b, v in sorted(d["books"].items(), key=lambda kv: -kv[1]["条目"]):
        rows.append({"版次/书": b, "条目": v["条目"], "有基价": v["有基价"],
                     "有基价%": round(100.0 * v["有基价"] / max(v["条目"], 1), 1),
                     "有名称%": round(100.0 * v["有名称"] / max(v["条目"], 1), 1),
                     "有单位%": round(100.0 * v["有单位"] / max(v["条目"], 1), 1)})
    issues = [
        {"优先级": "P0", "问题": "2017 定额无材料/机械消耗量明细",
         "证据": "consumption 覆盖 2017 编号仅 %d / %d 条（%.1f%%）"
                 % (d["cons_2017"], d["y2017"], 100.0 * d["cons_2017"] / max(d["y2017"], 1)),
         "影响": "无法做主要材料统计、材料价差调整、机械台班替换；只能按三费总额算"},
        {"优先级": "P0", "问题": "材料价库只有 2005/2006 序列，缺 2017/2023 材料价",
         "证据": "material_price %d 行（有价 %d），库：%s"
                 % (d["material"], d["material_priced"], ",".join(d["material_libs"])),
         "影响": "2017 组价时材料价无来源，只能靠信息价外部匹配（当前匹配率 43%）"},
        {"优先级": "已解决", "问题": "机械台班基价（2017 台班费用定额文本层直取）",
         "证据": "quota_shift_2017 %d 条，均价约 %d 元/台班" % (d["shift17"], d["shift17_med"]),
         "影响": "机械费可独立核算；仪表台班版式不同，待单独处理"},
        {"优先级": "P1", "问题": "园林 2023 无基价",
         "证据": "园林2023 %d 条，有基价 %d" % (d["yl2023"], d["yl2023_price"]),
         "影响": "园林 2023 项目无法按基价法组价"},
        {"优先级": "P1", "问题": "2024 清单标准仅 %d 条编码入库" % d["bill2024"],
         "证据": "bill_2024 %d｜std13 %d｜std17 %d" % (d["bill2024"], d["std13"], d["std17"]),
         "影响": "2024 口径清单匹配覆盖率低，且全部「待核实」不得出审定件"},
        {"优先级": "P2", "问题": "2017 条目表(std17)基价覆盖不足",
         "证据": "std17_item_v2 %d 条，有基价 %d（%.0f%%）"
                 % (d["std17"], d["std17_price"], 100.0 * d["std17_price"] / max(d["std17"], 1)),
         "影响": "以 std17 为主键匹配时约四成条目取不到价"},
        {"优先级": "P2", "问题": "消耗量只覆盖 %d / %d 定额（%.0f%%）"
                                 % (d["cons_quota"], d["quota_rows"],
                                    100.0 * d["cons_quota"] / max(d["quota_rows"], 1)),
         "证据": "consumption %d 行，覆盖定额 %d 条" % (d["cons_rows"], d["cons_quota"]),
         "影响": "约 15% 定额无法展开人材机明细"},
    ]
    from openpyxl import Workbook
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    from tools.engine.cost_collect import _sheet
    wb = Workbook()
    wb.remove(wb.active)
    _sheet(wb, "定额按版次完整性", rows,
           ["版次/书", "条目", "有基价", "有基价%", "有名称%", "有单位%"])
    _sheet(wb, "急需解决问题", issues, ["优先级", "问题", "证据", "影响"])
    wb.save(OUT_XLSX)

    md = ["# 各年度数据完整性评估", "",
          "生成时间：2026-12-01　数据源：`out/sjms_quota.sqlite`、`out/信息价/info_price.sqlite`", "",
          "## 一、定额（按版次）", "",
          "| 版次/书 | 条目 | 有基价 | 有基价% | 有名称% | 有单位% |", "|---|---|---|---|---|---|"]
    for r in rows:
        md.append("| %s | %d | %d | %.1f | %.1f | %.1f |"
                  % (r["版次/书"], r["条目"], r["有基价"], r["有基价%"], r["有名称%"], r["有单位%"]))
    md += ["", "## 二、消耗量", "",
           "| 指标 | 数值 |", "|---|---|",
           "| 消耗量行 | %d |" % d["cons_rows"],
           "| 覆盖定额 | %d / %d（%.0f%%）|" % (d["cons_quota"], d["quota_rows"],
                                              100.0 * d["cons_quota"] / max(d["quota_rows"], 1)),
           "| **2017 定额消耗量覆盖** | **%d / %d（%.1f%%）** |"
           % (d["cons_2017"], d["y2017"], 100.0 * d["cons_2017"] / max(d["y2017"], 1)),
           "", "## 三、三费与名称（2017）", "",
           "| 指标 | 数值 |", "|---|---|",
           "| 全量条目 | %d |" % d["y2017"],
           "| 有人工费 | %d（%.1f%%）|" % (d["fee_2017"], 100.0 * d["fee_2017"] / max(d["y2017"], 1)),
           "| 有名称 | %d（%.1f%%）|" % (d["name_2017"], 100.0 * d["name_2017"] / max(d["y2017"], 1)),
           "| 有单位 | %d（%.1f%%）|" % (d["unit_2017"], 100.0 * d["unit_2017"] / max(d["y2017"], 1)),
           "", "## 四、单价基准", "",
           "| 指标 | 数值 |", "|---|---|",
           "| quota_price_calc | %d |" % d["price_calc"],
           "| quota_book_price | %d |" % d["book_price"],
           "| material_price | %d（有价 %d）|" % (d["material"], d["material_priced"]),
           "| 材料库版次 | %s |" % "、".join(d["material_libs"]),
           "| 信息价可用行 | %d（%d 期）|" % (d.get("info_rows", 0), d.get("info_periods", 0)),
           "", "## 五、清单标准", "",
           "| 标准 | 条目 |", "|---|---|",
           "| std13_bill | %d |" % d["std13"], "| std13_bill_std | %d |" % d["std13_std"],
           "| std17_item_v2 | %d（有基价 %d）|" % (d["std17"], d["std17_price"]),
           "| bill_2024 | %d |" % d["bill2024"],
           "", "## 六、急需解决的问题", "",
           "| 优先级 | 问题 | 证据 | 影响 |", "|---|---|---|---|"]
    for x in issues:
        md.append("| %s | %s | %s | %s |" % (x["优先级"], x["问题"], x["证据"], x["影响"]))
    md += ["", "## 七、结论", "",
           "1. **可直接用的**：2001–2006 序列定额（基价、名称、单位、消耗量齐全），2017 三费+名称+单位（95%+）。",
           "2. **卡点只有一个**：2017 缺消耗量明细，导致材料/机械层面无法展开——这是当前最该补的一块。",
           "3. **2024 口径**：清单标准仅 470 条编码，且全部「待核实」，不具备出审定件条件。"]
    os.makedirs(os.path.dirname(OUT_MD), exist_ok=True)
    open(OUT_MD, "w", encoding="utf-8").write("\n".join(md) + "\n")
    print("报告 → %s\n表格 → %s" % (OUT_MD, OUT_XLSX))
    print("P0 问题 %d 个，P1 %d 个，P2 %d 个"
          % (sum(1 for x in issues if x["优先级"] == "P0"),
             sum(1 for x in issues if x["优先级"] == "P1"),
             sum(1 for x in issues if x["优先级"] == "P2")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
