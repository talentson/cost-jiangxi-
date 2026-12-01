# -*- coding: utf-8 -*-
"""一条命令出造价：cost_cli.py <project.json> [--out 结果.json] [--xlsx 报表.xlsx]

project.json 结构见 full_cost.build 的注释；支持：
  · 多单位工程（"单位工程": [{名称,专业,人工费,机械费}]）→ 分专业取费
  · 单专业（"专业": "建筑工程"）→ 单专业取费
  · 下浮率、计税方式、税率覆盖
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))


def _load(name, fname):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, fname))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


fc = _load("fc", "full_cost.py")
fee = _load("fee", "fee_engine.py")


def run(project: dict) -> dict:
    # 多单位工程 → 分专业取费
    if project.get("单位工程"):
        units = project["单位工程"]
        # 费率可取「费率」子对象，也支持顶层「计税」「税率」「地区」直接写
        rates = dict(project.get("费率") or {})
        for k_src, k_dst in (("计税", "计税"), ("税率", "税率"), ("地区", "地区")):
            if project.get(k_src) is not None and k_dst not in rates:
                rates[k_dst] = project[k_src]
        res = fee.compute_multi(units, tax_mode=rates.get("计税", "一般计税"),
                                region=rates.get("地区", "在市区"),
                                other=float(project.get("其他项目合计", 0) or 0),
                                tax_rate_override=rates.get("税率"),
                                other_items=project.get("其他项目"))
        down = float(project.get("下浮率", 0) or 0)
        concession = float(project.get("让利金额", 0) or 0)
        crate = float(project.get("让利率", 0) or 0)
        base = float(res["费用合计"])
        if crate and not concession:
            concession = round(base * crate / 100.0, 2)
        after_down = round(base * (1 - down / 100.0), 2)
        res["下浮率%"] = down
        res["下浮后总造价"] = after_down
        res["让利金额"] = round(concession, 2)
        res["让利后总造价"] = round(after_down - concession, 2)
        return res
    # 单专业
    return fc.build(project, project.get("费率", {}))


def main() -> int:
    if len(sys.argv) < 2:
        print("用法：cost_cli.py <project.json> [--out r.json]")
        return 2
    path = sys.argv[1]
    with open(path, encoding="utf-8") as fh:
        project = json.load(fh)
    r = run(project)
    out = None
    if "--out" in sys.argv:
        out = sys.argv[sys.argv.index("--out") + 1]
        with open(out, "w", encoding="utf-8") as fh:
            json.dump(r, fh, ensure_ascii=False, indent=2)
    keys = ("工程总造价", "费用合计", "下浮率%", "下浮后总造价", "让利金额", "让利后总造价",
            "税前工程造价", "规费", "税金", "企业管理费", "利润", "总价措施费")
    for k in keys:
        if k in r:
            v = r[k]
            print("  %-14s %s" % (k, format(v, ",.2f") if isinstance(v, (int, float)) else v))
    if out:
        print("  → %s" % out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
