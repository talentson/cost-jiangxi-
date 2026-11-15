# -*- coding: utf-8 -*-
"""把计价数据交付的 GBQ7 取费字段字典（out\\gbq7_取费字段字典.csv，37 条）映射到计算引擎字段。

能做的与不能做的（写清，不猜）：
  * 能：验证 `<基名>Rate / <基名>Amount / <基名>` 三件套命名规律、统计覆盖率、
       逐条给出「广联达字段 -> 引擎字段」的对应与置信度（确定/推定/待确认）；
  * 不能：给数值。GBQ7 本机无真实工程样本，字段有值与否待 A 轨导出件；
        Norm* 与 Rest1–5 的中文名是数据侧的启发式匹配，本脚本不替它定名。

输出：
  out\\engine\\gbq_fee_field_map.csv   映射表（含置信度与依据）
  out\\engine\\gbq_fee_field_map.json  同内容 + 统计

复现：& 'D:\\工作\\audit\\.venv\\Scripts\\python.exe' tools\\engine\\31_map_gbq_fee_fields.py
"""
import csv
import io
import json
import pathlib
import sys

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
BASE = pathlib.Path(__file__).resolve().parent.parent.parent
SRC = BASE / "out" / "gbq7_取费字段字典.csv"
OUT = BASE / "out" / "engine"

# 广联达基名 -> (引擎字段, 引擎中文名, 置信度, 依据/备注)
MAP = {
    "Labor": ("labor_fee", "人工费", "确定", "T06 一；=Σ工日×人工单价"),
    "Material": ("material_fee", "材料费", "确定", "T06 二；一般计税不含可抵扣进项"),
    "Machine": ("machine_fee", "机械费", "确定", "T06 三；=Σ台班×台班单价"),
    "PrimaryMaterial": ("primary_material_fee", "主材费", "确定", "未计价材料/主材，进 C 项"),
    "Equipment": ("equipment_fee", "设备费", "确定", "未计价材料/设备，进 C 项"),
    "Overhead": ("company_overhead", "管理费", "确定", "T03 企业管理费；一般计税含附加税"),
    "Profit": ("profit", "利润", "确定", "T03"),
    "LevyFee": ("levy_fee", "规费", "确定", "T04 社保+公积金+排污"),
    "Tax": ("tax", "税金", "确定", "T05/T07/T08；一般计税=增值税9%"),
    "Risk": ("risk_fee", "风险费", "确定", "综合单价含「一定范围内风险」"),
    "Direct": ("direct_fee", "直接费", "确定", "人工+材料+机具（程序 A/一）"),
    "LMMBalance": ("price_diff", "人材机价差", "确定", "T08 七；只计取税金"),
    "HSE": ("hse_fee", "安全文明施工费", "确定", "T01 父项 = 安全文明环保 + 临时设施"),
    "EnvironmentalProtection": ("safety_civil_env", "安全文明环保费", "确定", "T01 E11"),
    "TemporaryFacilities": ("temp_facility", "临时设施费", "确定", "T01 E12"),
    "OrganizationalMeasure": ("other_total_measure", "组织措施费", "确定", "T02 其他总价措施费"),
    "WinterMonsoonConstructFee": ("winter_monsoon_fee", "冬雨季施工增加费", "确定",
                                  "T02 其他总价措施子项；无独立基数字段（按父项基数）"),
    "ConstructMeasure": ("construct_measure_fee", "施工措施项目费", "推定",
                         "疑似单价措施合计，与 T07「二 单价措施」口径待核；无独立基数字段"),
    "ProjectBlowdownFee": ("sewage_fee", "工程排污费", "确定", "T04 I3"),
    "AdditionalTaxesAndFees": ("surtax", "附加税费", "确定",
                               "一般计税并入管理费（T06 注2）；简易计税进税金（T05）"),
    "ValueAddedTax": ("vat", "增值税", "确定", "T05 计费基础=不含进项税税前造价"),
    "CompanyOverhead": ("company_overhead", "企业管理费", "推定",
                        "与 Overhead 同族：疑 Overhead=管理费(含附加税)、CompanyOverhead=企业管理费(不含)；待样本验"),
    "OSMaterial": ("owner_supplied_material_fee", "甲供材料费", "确定", "甲供材，结算需扣回"),
    "Provisional": ("provisional_estimate", "暂估价", "确定", "其他项目费内、结算按实调整"),
    "NormLabor": ("norm_labor_fee", "定额人工费", "推定", "中文名启发式；对应取费基数 RGF"),
    "NormMaterial": ("norm_material_fee", "定额材料费", "推定", "同上"),
    "NormMachine": ("norm_machine_fee", "定额机械费", "推定", "同上"),
    "NormPrimaryMaterial": ("norm_primary_material_fee", "定额主材费", "推定", "同上"),
    "NormEquipment": ("norm_equipment_fee", "定额设备费", "推定", "同上"),
    "NormOverhead": ("norm_company_overhead", "定额管理费", "推定", "同上"),
    "NormProfit": ("norm_profit", "定额利润", "推定", "同上"),
    "NormOther": ("norm_other", "定额其他", "待确认", "数据侧中文名记为「材料」，存疑"),
    "Rest1": ("rest1", "费用1", "待确认", "语义未定，不得当已知项使用"),
    "Rest2": ("rest2", "费用2", "待确认", "同上"),
    "Rest3": ("rest3", "费用3", "待确认", "同上"),
    "Rest4": ("rest4", "费用4", "待确认", "同上"),
    "Rest5": ("rest5", "费用5", "待确认", "同上"),
}


def main():
    rows = list(csv.DictReader(open(SRC, encoding="utf-8-sig")))
    out = []
    stats = {"总条数": len(rows), "三件套完整": 0, "基数字段缺失": 0,
             "确定": 0, "推定": 0, "待确认": 0, "未映射": 0}
    for r in rows:
        base = r["基名"].strip()
        e_rate = r["费率字段"].strip()
        e_amount = r["金额字段"].strip()
        e_base = r["基数字段"].strip()
        cn = r["中文名"].strip()
        ok = (e_rate == base + "Rate" and e_amount == base + "Amount")
        if ok:
            stats["三件套完整"] += 1
        if not e_base:
            stats["基数字段缺失"] += 1
        m = MAP.get(base)
        if m is None:
            stats["未映射"] += 1
            engine_key, engine_cn, conf, why = "", "", "未映射", "字典新增项，需人工定名"
        else:
            engine_key, engine_cn, conf, why = m
            stats[conf] = stats.get(conf, 0) + 1
        out.append({"广联达基名": base, "费率字段": e_rate, "金额字段": e_amount,
                    "基数字段": e_base, "广联达中文名": cn,
                    "引擎字段": engine_key, "引擎中文名": engine_cn,
                    "三件套": "OK" if ok else "不符",
                    "置信度": conf, "依据/备注": why})

    OUT.mkdir(parents=True, exist_ok=True)
    csv_path = OUT / "gbq_fee_field_map.csv"
    with open(csv_path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0].keys()))
        w.writeheader()
        w.writerows(out)
    json_path = OUT / "gbq_fee_field_map.json"
    json_path.write_text(json.dumps({
        "源文件": str(SRC), "统计": stats, "映射": out,
        "口径": "字段映射只证明命名与被引用位置，不代表有值；数值须等 A 轨真实工程导出件",
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    print("源:", SRC.name, "条数", stats["总条数"])
    print("统计:", json.dumps(stats, ensure_ascii=False))
    print("映射表:", csv_path)
    # 置信度非确定的明示出来
    for r in out:
        if r["置信度"] != "确定":
            print("  [%s] %-26s -> %-28s %s" % (r["置信度"], r["广联达基名"],
                                                r["引擎字段"] or "(未映射)", r["广联达中文名"]))
    return 0 if stats["未映射"] == 0 and stats["三件套完整"] == stats["总条数"] else 1


if __name__ == "__main__":
    sys.exit(main())
