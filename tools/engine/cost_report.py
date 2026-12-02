# -*- coding: utf-8 -*-
"""造价结果导出：把 full_cost / compute_multi 的结果写成可交付的多表簿。"""
from __future__ import annotations

import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out"))


def export(result: dict, path: str) -> str:
    from openpyxl import Workbook
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    from tools.engine.cost_collect import _sheet
    wb = Workbook()
    wb.remove(wb.active)

    # 1) 造价汇总
    summary = []
    keys = [("分部分项", "分部分项工程费"),
            ("材料价差合计", "材料价差（只计税）"), ("措施一(脚手架/模板)", "单价措施费（脚手架/模板）"),
            ("措施二(垂直运输等)", "单价措施（垂直运输/机械/降水）"),
            ("总价措施费", "总价措施费"), ("其他项目", "其他项目费"),
            ("企业管理费", "企业管理费"), ("利润", "利润"), ("规费", "规费"),
            ("税前造价", "税前工程造价"), ("税前工程造价", "税前工程造价"),
            ("税金", "税金 / 增值税"), ("工程总造价", "工程总造价"),
            ("费用合计", "费用合计"), ("下浮率%", "下浮率(%)"),
            ("下浮后总造价", "下浮后总造价")]
    seen = set()
    for k, label in keys:
        if k in result and label not in seen:
            v = result[k]
            summary.append({"项目": label, "金额/数值": v})
            seen.add(label)
    _sheet(wb, "造价汇总", summary, ["项目", "金额/数值"])

    # 2) 分专业（多专业项目）
    if result.get("分专业"):
        rows = []
        for p in result["分专业"]:
            rows.append({"单位工程": p.get("单位工程"), "专业": p.get("专业"),
                         "分部分项": p.get("分部分项"), "人工费": p.get("人工费"),
                         "机械费": p.get("机械费"), "总价措施费": p.get("总价措施费"),
                         "企业管理费": p.get("企业管理费"), "利润": p.get("利润"),
                         "规费": p.get("规费"), "税前工程造价": p.get("税前工程造价")})
        _sheet(wb, "分专业", rows,
               ["单位工程", "专业", "分部分项", "人工费", "机械费", "总价措施费",
                "企业管理费", "利润", "规费", "税前工程造价"])

    # 3) 清单明细
    if result.get("清单明细"):
        rows = []
        for x in result["清单明细"]:
            rows.append({"清单": x.get("清单"), "定额编号": x.get("定额编号"),
                         "定额量": x.get("定额量"), "基价": x.get("基价"),
                         "人工费": x.get("人工费"), "材料费": x.get("材料费"),
                         "机械费": x.get("机械费"), "合价": x.get("合价"),
                         "管理费": x.get("管理费"), "利润": x.get("利润"),
                         "综合单价": x.get("综合单价"), "状态": x.get("状态")})
        _sheet(wb, "清单明细", rows,
               ["清单", "定额编号", "定额量", "基价", "人工费", "材料费", "机械费",
                "合价", "管理费", "利润", "综合单价", "状态"])

    # 3.5) 材料价差（若清单明细里带出）
    diff_rows = []
    for x in (result.get("清单明细") or []):
        for d in (x.get("价差明细") or []):
            diff_rows.append({"子目": x.get("定额编号"), "材料": d.get("材料"),
                              "单位": d.get("单位"), "定额基准价": d.get("定额基准价"),
                              "信息价(含税)": d.get("信息价(含税)"),
                              "信息价(除税)": d.get("信息价"),
                              "税率%": d.get("税率"), "用量": d.get("用量"),
                              "价差金额": d.get("价差金额"), "状态": d.get("状态")})
    if diff_rows:
        _sheet(wb, "材料价差", diff_rows,
               ["子目", "材料", "单位", "定额基准价", "信息价(含税)", "信息价(除税)",
                "税率%", "用量", "价差金额", "状态"])

    # 4) 措施明细
    m1 = (result.get("措施一明细") or {}).get("措施项目") or []
    m2 = (result.get("措施二明细") or {}).get("措施二") or []
    rows = []
    for x in m1:
        rows.append({"类别": "措施一", "项目": x.get("名称"), "子目": x.get("子目"),
                     "定额量": x.get("定额量"), "基价": x.get("基价"),
                     "合价": x.get("合价"), "人工费": x.get("人工费"), "依据": x.get("依据")})
    for x in m2:
        rows.append({"类别": "措施二", "项目": x.get("项"), "子目": x.get("子目"),
                     "定额量": x.get("定额量") or x.get("档"), "基价": x.get("基价"),
                     "合价": x.get("合价"), "人工费": x.get("人工费"), "依据": x.get("说明")})
    if rows:
        _sheet(wb, "措施明细", rows, ["类别", "项目", "子目", "定额量", "基价", "合价", "人工费", "依据"])

    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    wb.save(path)
    return path


def main() -> int:
    import importlib.util
    here = os.path.dirname(os.path.abspath(__file__))
    spec = importlib.util.spec_from_file_location("fc", os.path.join(here, "full_cost.py"))
    fc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fc)
    project = {"专业": "建筑工程", "结构类型": "框架结构", "檐高": 45, "建筑面积": 8000,
               "层高": 4.2, "清单": [{"名称": "现浇混凝土矩形梁", "单位": "m3", "工程量": 120,
                                      "定额": "FJ17-5-17"}],
               "混凝土": [{"构件": "梁", "体积": 120, "b": 0.3, "h": 0.6}],
               "大型机械": [{"机型": "自升式塔式起重机", "台次": 1}]}
    r = fc.build(project, {"计税": "一般计税", "税率": 9})
    out = export(r, os.path.join(ROOT, "造价资料采集-江西", "00_清单", "造价成果示例.xlsx"))
    print("总造价 %s → %s" % (format(r["工程总造价"], ",.2f"), out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
