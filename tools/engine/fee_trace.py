# -*- coding: utf-8 -*-
"""取费追溯：把总造价拆成「基数 × 费率 = 金额」的层级结构，供 CLI/Web/报表共用。"""
from __future__ import annotations

import os
from decimal import Decimal

from tools.engine import fee_program
from tools.engine.pricing import price_std17_project
from tools.engine.proj2017_report import load_project

D = Decimal
ZERO = D(0)


def fee_trace(project_dir: str, profession: str = "建筑工程") -> dict:
    project = load_project(os.path.join(project_dir, "project.db"))
    price = price_std17_project(project, profession)
    fee = price.fee
    rates = fee_program.load_rates_2017(profession)
    parts = getattr(price, "parts", {}) or {}
    labor = parts.get("定额人工费", ZERO)
    machine = parts.get("机械费", ZERO)
    cs_rate = sum((rates.get(k, ZERO) for k in
                   ("安全文明环保费", "临时设施费", "其他总价措施费")), ZERO)
    gf_rate = sum((rates.get(k, ZERO) for k in
                   ("社会保险费", "住房公积金", "工程排污费")), ZERO)
    tax_rate = rates.get("_税金_一般计税", D(9))
    items = [
        {"seq": "一", "name": "分部分项工程费", "amount": str(fee.get("分部分项")),
         "base": None, "rate": None,
         "note": "按定额基价汇总（人工 %s + 材料/机械 + 管理费 + 利润）" % parts.get("人工费")},
        {"seq": "二", "name": "措施项目费", "amount": str(fee.get("措施")),
         "base": str(labor), "rate": str(cs_rate),
         "note": "安全文明环保费+临时设施费+其他总价措施费（基数：定额人工费）"},
        {"seq": "四", "name": "规费", "amount": str(fee.get("规费")),
         "base": str(labor + machine), "rate": str(gf_rate),
         "note": "社保+公积金+排污（基数：定额人工费+定额机械费，机械 %s）" % machine},
        {"seq": "五", "name": "税金", "amount": str(fee.get("税金")),
         "base": str(fee.get("分部分项", ZERO) + fee.get("措施", ZERO) + fee.get("其他", ZERO)
                      + fee.get("规费", ZERO)),
         "rate": str(tax_rate), "note": "一般计税 9%%（基数：分部分项+措施+其他+规费）"},
    ]
    total = fee.get("总造价", ZERO)
    s = sum((fee.get(k, ZERO) for k in ("分部分项", "措施", "其他", "规费", "税金")), ZERO)
    return {"project": getattr(project, "name", os.path.basename(project_dir)),
            "system": price.system_id, "status": price.status,
            "profession": profession, "items": items,
            "total": str(total), "sum": str(s), "diff": str(s - total),
            "balanced": abs(s - total) <= D("0.01")}
