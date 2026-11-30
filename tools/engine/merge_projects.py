# -*- coding: utf-8 -*-
"""把同一项目的多份公告合并成「项目主表」：控制价 / 中标价 / 合同价对齐。

合并键：项目名称规范化（去[区县]前缀、去标点、去"（中标候选人）"等后缀）。
优先级：官方平台 > 政府购买服务 > 部门网站 > 聚合站。
"""
from __future__ import annotations

import json
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out"))
BASE = os.path.join(ROOT, "造价资料采集-江西")
DATA = os.path.join(BASE, "data.jsonl")
ENR = os.path.join(BASE, "02_官方抓取", "enriched.jsonl")
OUT = os.path.join(BASE, "00_清单", "项目主表.xlsx")
SRC_RANK = {"江西省公共资源交易平台": 0, "江西省公共资源交易平台（官方）": 0,
            "江西省政府采购网": 1, "电子卖场": 1, "中介超市": 2, "部门": 3}


def norm(name: str) -> str:
    n = str(name or "")
    n = re.sub(r"^\[[^\]]{2,10}\]", "", n)
    n = re.sub(r"(（[^）]*）|\([^)]*\))$", "", n)
    for kw in ("中标候选人公示", "中标结果公示", "招标公告", "结果公示", "合同公告", "中标结果"):
        n = n.replace(kw, "")
    n = re.sub(r"[（(].{0,12}(公示|公告|候选人|结果).{0,12}[)）]", "", n)
    return re.sub(r"[\s　·、，,。;；:：]+", "", n)


def load() -> list[dict]:
    rows = [json.loads(l) for l in open(DATA, encoding="utf-8") if l.strip()]
    if os.path.isfile(ENR):
        by_link: dict[str, dict] = {}
        for l in open(ENR, encoding="utf-8"):
            try:
                r = json.loads(l)
            except json.JSONDecodeError:
                continue
            by_link[r.get("链接")] = r
        for r in rows:
            extra = by_link.get(r.get("链接")) or {}
            for k in ("招标控制价", "中标价", "投标报价", "合同金额", "招标人"):
                if extra.get(k) and not r.get(k):
                    r[k] = extra[k]
    return rows


def main() -> int:
    rows = load()
    groups: dict[str, dict] = {}
    for r in rows:
        key = norm(r.get("项目名称"))
        if not key:
            continue
        g = groups.setdefault(key, {"原件": "", "项目名称": r.get("项目名称"), "地区": r.get("地区"),
                                    "年份": r.get("年份"), "项目类型": r.get("项目类型"),
                                    "建设单位": r.get("建设单位") or r.get("招标人") or "",
                                    "控制价": None, "中标价": None, "合同价": None,
                                    "公告数": 0, "资料类型": [], "链接": []})
        g["公告数"] += 1
        if r.get("原件") == "已归档":
            g["原件"] = "已归档"
        g["资料类型"].append(r.get("资料类型", ""))
        g["链接"].append(r.get("链接", ""))
        for k, src in (("控制价", "招标控制价(元)"), ("控制价", "招标控制价"),
                       ("中标价", "中标价"), ("中标价", "投标报价"), ("合同价", "合同金额")):
            v = r.get(src)
            if v:
                try:
                    f = float(str(v).replace(",", ""))
                except ValueError:
                    continue
                if f > 0 and (g[k] is None or f > 0):
                    g[k] = f
        if not g["建设单位"]:
            g["建设单位"] = r.get("建设单位") or ""
    out = []
    for g in groups.values():
        ctrl, win = g["控制价"], g["中标价"]
        # 口径校验：中标价/控制价 应落在 0.5~1.05；越界说明单位或字段错配，不算下浮率
        ok = bool(ctrl and win and 0.5 <= win / ctrl <= 1.05)
        rate = round(win / ctrl * 100, 2) if ok else None
        out.append({**{k: g[k] for k in ("项目名称", "地区", "年份", "项目类型", "建设单位",
                                          "控制价", "中标价", "合同价", "公告数", "原件")},
                    "下浮率%": round(100 - rate, 2) if rate else None,
                    "口径": "正常" if ok else ("缺控制价" if not ctrl else
                                                ("缺中标价" if not win else "金额口径异常")),
                    "资料类型": "、".join(sorted(set(x for x in g["资料类型"] if x)))[:60],
                    "链接": g["链接"][0]})
    out.sort(key=lambda x: (str(x["地区"]), str(x["年份"]), -(x["控制价"] or 0)))
    from openpyxl import Workbook
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    from tools.engine.cost_collect import _sheet
    wb = Workbook()
    wb.remove(wb.active)
    cols = ["项目名称", "地区", "年份", "项目类型", "建设单位", "控制价", "中标价", "合同价",
            "下浮率%", "口径", "公告数", "原件", "资料类型", "链接"]
    _sheet(wb, "项目主表", out, cols)
    import statistics as _st
    dist = []
    for dim in ("项目类型", "年份"):
        groups: dict[str, list[float]] = {}
        for x in out:
            if x["控制价"] and x["中标价"] and x["控制价"] > 0 and 0.5 <= x["中标价"] / x["控制价"] <= 1.05:
                r = 100 - x["中标价"] / x["控制价"] * 100
                groups.setdefault(str(x.get(dim) or "未标"), []).append(round(r, 2))
        for k, v in sorted(groups.items(), key=lambda kv: -len(kv[1])):
            dist.append({"维度": dim, "取值": k, "样本数": len(v),
                         "平均下浮%": round(sum(v) / len(v), 2),
                         "最小%": min(v), "中位%": round(_st.median(v), 2), "最大%": max(v)})
    _sheet(wb, "下浮率分布", dist, ["维度", "取值", "样本数", "平均下浮%", "最小%", "中位%", "最大%"])
    # 三价对比异常（控制价 / 中标价 / 合同价）
    flags = []
    for x in out:
        c, w, h = x["控制价"], x["中标价"], x["合同价"]
        issues = []
        if c and w:
            r = w / c
            if r > 1.0:
                issues.append("中标价高于控制价")
            elif r < 0.5:
                issues.append("下浮超50%")
            elif abs(r - 1) < 1e-9:
                issues.append("零下浮（控制价=中标价）")
        if w and h and abs(h - w) > max(1.0, w * 0.001):
            issues.append("合同价≠中标价（差 %.2f）" % (h - w))
        if issues:
            flags.append({"项目名称": x["项目名称"], "地区": x["地区"], "年份": x["年份"],
                          "控制价": c, "中标价": w, "合同价": h,
                          "下浮率%": x["下浮率%"], "异常": "；".join(issues), "链接": x["链接"]})
    _sheet(wb, "三价异常", flags, ["项目名称", "地区", "年份", "控制价", "中标价", "合同价",
                                   "下浮率%", "异常", "链接"])
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    wb.save(OUT)
    priced = sum(1 for x in out if x["控制价"])
    print("主表 %d 个项目，其中有控制价 %d、有中标价 %d → %s"
          % (len(out), priced, sum(1 for x in out if x["中标价"]), OUT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
