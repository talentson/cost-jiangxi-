# -*- coding: utf-8 -*-
"""措施项目装配：单价措施（脚手架/模板/垂直运输）+ 超高增加，按规则算量与计价。"""
from __future__ import annotations

import importlib.util
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))


def _load(name, fname):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, fname))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


sc = _load("sc", "scaffold.py")
fw = _load("fw", "formwork.py")
q17 = _load("q17", "quota2017_calc.py")


def _labor_of(code: str, book: str = "2017") -> float:
    """取某定额子目的单位人工费（元/定额单位）。"""
    it = q17.load_norm(code, book=book)
    return float(it.cost()["人工费"]) if it else 0.0


def build(project: dict) -> dict:
    """project = {
         "结构类型": "框架结构", "檐高": 45, "建筑面积": 8000,
         "外墙周长": 260, "层高": 4.2,
         "混凝土": [{"构件":"梁","体积":120,"b":0.3,"h":0.6}, …]
       }"""
    items = []
    # 1) 综合脚手架（按建筑面积 + 檐高档）
    pick = sc.pick_comprehensive(project.get("结构类型", ""), float(project.get("檐高", 0)))
    if pick.get("状态") == "OK":
        q = sc.qty_area(float(project.get("建筑面积", 0)))
        amount = round(float(q["定额量"]) * float(pick["基价"] or 0), 2)
        lab = _labor_of(pick["子目"])
        items.append({"名称": "综合脚手架", "子目": pick["子目"], "定额名": pick["名称"],
                      "定额量": q["定额量"], "基价": pick["基价"], "合价": amount,
                      "人工费": round(lab * float(q["定额量"]), 2),
                      "依据": pick["说明"] + "；" + q["说明"]})
    # 2) 外脚手架（如需单列，按外墙垂直投影）
    if project.get("外墙周长") and project.get("檐高"):
        qq = sc.qty_wall_face(float(project["外墙周长"]), float(project["檐高"]))
        items.append({"名称": "外脚手架(垂直投影)", "定额量": qq["定额量"],
                      "面积": qq["面积"], "合价": None, "依据": qq["说明"],
                      "备注": "按需与综合脚手架二选一，不重复计取"})
    # 3) 满堂脚手架（层高 >3.6m）
    fh = float(project.get("层高", 0) or 0)
    if fh > 3.6 and project.get("建筑面积"):
        q3 = sc.qty_full_hall(float(project["建筑面积"]), fh)
        items.append({"名称": "满堂脚手架", "定额量": q3["定额量"],
                      "增加层": q3.get("增加层"), "合价": None, "依据": q3["说明"]})
    # 4) 模板（按构件几何）
    tm_total = 0.0
    tm_detail = []
    for c in project.get("混凝土", []):
        kind = c.get("构件", "")
        dims = {k: v for k, v in c.items() if k not in ("构件", "体积")}
        r = fw.formwork_qty(float(c.get("体积", 0)), kind, **dims)
        if r.get("模板量") is None:
            tm_detail.append({"构件": kind, "错误": r.get("说明")})
            continue
        tm_total += float(r["模板量"])
        tm_detail.append({"构件": kind, "体积": c.get("体积"), "模板量": r["模板量"],
                          "系数": r["系数"], "依据": r["说明"]})
    if tm_detail:
        items.append({"名称": "混凝土模板", "模板量合计": round(tm_total, 2),
                      "明细": tm_detail, "合价": None})
    # 5) 超高模板
    oh = sc.over_height_formwork(tm_total, fh)
    if oh.get("超高量"):
        items.append({"名称": "超高模板增加", "超高量": oh["超高量"],
                      "倍数": oh.get("增加倍数"), "依据": oh["说明"], "合价": None})
    return {"措施项目": items,
            "可计价项": [i for i in items if i.get("合价")],
            "合计(已计价)": round(sum(i["合价"] for i in items if i.get("合价")), 2),
            "人工费合计": round(sum(i.get("人工费") or 0 for i in items), 2)}


def demo() -> int:
    p = {"结构类型": "框架结构", "檐高": 45, "建筑面积": 8000, "外墙周长": 260, "层高": 4.2,
         "混凝土": [{"构件": "梁", "体积": 120, "b": 0.3, "h": 0.6},
                    {"构件": "板", "体积": 300, "t": 0.12},
                    {"构件": "柱", "体积": 60, "b": 0.5, "h": 0.5}]}
    r = build(p)
    for i in r["措施项目"]:
        line = "  %-18s" % i["名称"]
        if i.get("定额量") is not None:
            line += " 定额量 %-8s 基价 %-9s 合价 %s" % (i.get("定额量"), i.get("基价"), i.get("合价"))
        if i.get("模板量合计") is not None:
            line += " 模板量 %s" % i.get("模板量合计")
        if i.get("超高量") is not None:
            line += " 超高量 %s（%s 倍）" % (i.get("超高量"), i.get("倍数"))
        print(line)
    print("已计价合计 %.2f" % r["合计(已计价)"])
    return 0


if __name__ == "__main__":
    raise SystemExit(demo())
