# -*- coding: utf-8 -*-
"""把计价数据交付的江西交换标准（XSD V4.0 + 17 个 .gxt）拆成引擎可用的两张映射表：

  1) out\\engine\\gld_table_map.csv   34 个广联达 GSP 表 -> 引擎实体（boq_item/norm_item/lmm_detail/...）
  2) out\\engine\\jx_xml_attr_map.csv  费用类 XML 属性 <- GSP 源表达式（清单费用/定额费用节点）

口径：只做结构映射，不做算价；`.gxt` 的 `Fround/IIF/[]sum` 是映射引擎语法，不是计价公式（数据侧已声明）。
写入侧（生成 V4.0 XML 再让广联达导入）**未实测**，一律标「待核实」。

复现：& 'D:\\工作\\audit\\.venv\\Scripts\\python.exe' tools\\engine\\32_map_gld_tables.py
"""
import csv
import io
import json
import pathlib
import sys
from collections import Counter

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
BASE = pathlib.Path(__file__).resolve().parent.parent.parent
JX = BASE / "out" / "jx_interface"
OUT = BASE / "out" / "engine"

# GSP 表 -> (引擎实体, 层级, 说明, 置信度)
TABLE_MAP = {
    "Option": ("unit_project", "单位工程", "单位工程级选项/参数（含取费设置）", "确定"),
    "BidNode": ("project", "项目", "标段/项目节点", "确定"),
    "Summary": ("calc_step", "汇总", "单位工程费用汇总行", "推定"),
    "FBFX:BQItem": ("boq_item", "清单项", "分部分项清单项", "确定"),
    "FBFX:BQItemTitle": ("division", "分部", "清单章节/节", "确定"),
    "FBFX:BQItemRate": ("boq_price", "清单项", "清单综合单价/费用（清单费用节点）", "确定"),
    "FBFX:BQItemAmount": ("boq_price", "清单项", "清单综合合价", "确定"),
    "FBFX:BQKeyWord": ("boq_item", "清单项", "清单关键字/特征关键词", "推定"),
    "FBFX:NormItem": ("norm_item", "定额子目", "清单明细下的定额子目", "确定"),
    "FBFX:NormItemInfo": ("norm_item", "定额子目", "定额子目信息（综合单价/合价/类型/定额明细）", "确定"),
    "FBFX:NormItemRateExt": ("norm_consumption", "定额子目", "定额费用子目（人工/材料/机械等费用项）", "推定"),
    "FBFX:LMMDetail": ("lmm_detail", "工料机", "定额明细下的工料机子目", "确定"),
    "CSXM:MeasureItem": ("measure_item", "单价措施", "措施项目清单项", "确定"),
    "CSXM:MeasureItemRate": ("measure_price", "单价措施", "措施项综合单价", "确定"),
    "CSXM:MeasureItemAmount": ("measure_price", "单价措施", "措施项合价", "确定"),
    "CSXM:NormItem": ("norm_item", "单价措施", "措施项下的定额子目", "确定"),
    "CSXM:NormItemInfo": ("norm_item", "单价措施", "措施定额子目信息", "确定"),
    "CSXM:LMMDetail": ("lmm_detail", "工料机", "措施项工料机明细", "确定"),
    "MeaureBigMachine": ("measure_item", "单价措施", "大型机械进出场/安拆（原文拼写 Meaure）", "确定"),
    "DayWorkItem": ("other_item", "其他项目", "计日工", "确定"),
    "DayWorkItemTitle": ("other_item", "其他项目", "计日工标题/分组", "推定"),
    "OtherItem": ("other_item", "其他项目", "其他项目费", "确定"),
    "OtherItemFeesDetail": ("other_item", "其他项目", "其他项目费用明细", "确定"),
    "OtherSetting": ("unit_project", "单位工程", "其他项目设置", "推定"),
    "OverallServiceCost": ("other_item", "其他项目", "总承包服务费", "确定"),
    "ProvisionalAmountDetail": ("other_item", "其他项目", "暂列金额明细", "确定"),
    "ProvisionalResource": ("price_info", "人材机", "暂估材料/设备", "确定"),
    "ProjectProvisionalResDetail": ("other_item", "其他项目", "专业工程暂估价明细", "确定"),
    "JobRateExt": ("fee_standard", "取费", "取费扩展字段（费用程序挂接）", "推定"),
    "CBRCL": ("resource", "人材机", "材料（承包方）价格表", "推定"),
    "FBRCL": ("resource", "人材机", "发包方材料价格表", "推定"),
    "ZGCL": ("resource", "人材机", "暂估材料", "推定"),
    "ZYCL": ("resource", "人材机", "主要材料", "推定"),
    "XPSCL": ("resource", "人材机", "信息价材料", "推定"),
}

FEE_ATTRS = ("人工费", "材料费", "机械使用费", "管理费", "利润", "风险费", "进项税额",
             "人材机价差", "计价基数", "暂估价", "合计", "金额")


def main():
    node = list(csv.DictReader(open(JX / "映射_NodeRule.csv", encoding="utf-8-sig")))
    attr = list(csv.DictReader(open(JX / "映射_AttributeRule.csv", encoding="utf-8-sig")))
    field = list(csv.DictReader(open(JX / "映射_FieldRule.csv", encoding="utf-8-sig")))
    xsd = list(csv.DictReader(open(JX / "接口XSD_字段清单.csv", encoding="utf-8-sig")))

    tables = sorted({r["GSP表"] for r in node})
    rows, missing = [], []
    for t in tables:
        m = TABLE_MAP.get(t)
        if m is None:
            missing.append(t)
            m = ("(待定)", "", "字典新增表，需人工映射", "未映射")
        rows.append({"GSP库": "BusinessDB", "GSP表": t, "引擎实体": m[0],
                     "层级": m[1], "说明": m[2], "置信度": m[3]})
    out_csv = OUT / "gld_table_map.csv"
    with open(out_csv, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    # 费用类 XML 属性映射（清单费用 / 定额费用节点）
    fee_rows = []
    for r in attr:
        name = r["XML属性"]
        if any(k in name for k in FEE_ATTRS):
            fee_rows.append({"XML属性": name, "源类型": r["源类型"],
                             "源表达式": r["源表达式"].strip("'\""),
                             "NullValue": r["NullValue"], "文件": r["文件"],
                             "是否估算数据": r["IsEstiData"]})
    # 去重（同一属性同一表达式只留一行）
    seen, uniq = set(), []
    for r in fee_rows:
        key = (r["XML属性"], r["源表达式"])
        if key in seen:
            continue
        seen.add(key)
        uniq.append(r)
    out_attr = OUT / "jx_xml_attr_map.csv"
    with open(out_attr, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(uniq[0].keys()))
        w.writeheader()
        w.writerows(uniq)

    stats = {
        "NodeRule": len(node), "AttributeRule": len(attr), "FieldRule": len(field),
        "XSD字段清单": len(xsd),
        "GSP表去重": len(tables), "已映射": len(rows) - len(missing), "未映射": len(missing),
        "未映射表": missing,
        "费用类属性去重": len(uniq),
        "置信度分布": dict(Counter(r["置信度"] for r in rows)),
        "XSD版本数": len({r["XSD"] for r in xsd}),
    }
    (OUT / "gld_table_map.json").write_text(json.dumps(
        {"统计": stats, "表映射": rows, "费用属性": uniq,
         "口径": "结构映射；.gxt 的 Fround/IIF/[]sum 是映射引擎语法不是计价公式；"
                 "生成 V4.0 XML 并由广联达导入【未实测】，一律待核实"},
        ensure_ascii=False, indent=2), encoding="utf-8")
    print("统计:", json.dumps(stats, ensure_ascii=False))
    print("表映射:", out_csv)
    print("费用属性:", out_attr)
    for r in uniq[:12]:
        print("  %-14s <- %-50s" % (r["XML属性"], r["源表达式"][:50]))
    return 0 if not missing else 1


if __name__ == "__main__":
    sys.exit(main())
