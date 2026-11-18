# -*- coding: utf-8 -*-
"""建标[2013]44号《建筑安装工程费用项目组成》结构登记 + 与本项目费率键的对齐检查。

依据：`samples/规范2013/txt/按造价形成划分_utf8.txt`（附件2 原文）与 `按费用构成要素划分_utf8.txt`（附件1）。
用途：费率文件换版（2017→2024）时，用本登记表机检出「官方有、我们没收」的费用项，避免静默漏项。
"""
from __future__ import annotations

# 附件2：按造价形成划分
STRUCTURE: dict[str, list[str]] = {
    "分部分项工程费": ["人工费", "材料费", "施工机具使用费", "企业管理费", "利润"],
    "措施项目费": [
        "安全文明施工费", "夜间施工增加费", "二次搬运费", "冬雨季施工增加费",
        "已完工程及设备保护费", "工程定位复测费", "特殊地区施工增加费",
        "大型机械设备进出场及安拆费", "脚手架工程费",
    ],
    "其他项目费": ["暂列金额", "计日工", "总承包服务费"],
    "规费": ["社会保险费", "住房公积金", "工程排污费"],
    "税金": ["增值税", "附加税"],
}

# 安全文明施工费的四个子项（附件2 第（二）1 条）
SAFETY_SUBITEMS = ["环境保护费", "文明施工费", "安全施工费", "临时设施费"]

# 本项目 2017 费率文件的键 → 官方项（多项打包为「其他总价措施费」时在 note 里写明）
MAP_2017: dict[str, tuple[str, str]] = {
    "安全文明环保费": ("措施项目费", "安全文明施工费(环境保护+文明施工+安全施工)"),
    "临时设施费": ("措施项目费", "安全文明施工费(临时设施)"),
    "其他总价措施费": ("措施项目费", "夜间/二次搬运/冬雨季/已完工程保护/定位复测/特殊地区/大型机械进出场/脚手架（打包）"),
    "企业管理费": ("分部分项工程费", "企业管理费"),
    "利润": ("分部分项工程费", "利润"),
    "社会保险费": ("规费", "社会保险费"),
    "住房公积金": ("规费", "住房公积金"),
    "工程排污费": ("规费", "工程排污费"),
    "税金_一般计税": ("税金", "增值税(一般计税 9%)"),
    "附加税_市区": ("税金", "附加税(市区)"),
    "附加税_县城": ("税金", "附加税(县城/镇)"),
    "附加税_其他": ("税金", "附加税(其他)"),
}


def coverage(rate_keys: list[str] | set[str]) -> dict:
    """给定费率键集合，报官方各大类是否都有着落。"""
    keys = set(rate_keys or [])
    modeled: dict[str, list[str]] = {k: [] for k in STRUCTURE}
    unmapped: list[str] = []
    for key in sorted(keys):
        if key.startswith("_"):
            continue
        hit = MAP_2017.get(key)
        if not hit:
            unmapped.append(key)
            continue
        group, label = hit
        modeled.setdefault(group, []).append(label)
    # 其他项目费由工程数据（O 参数：暂列金额/计日工/总承包服务费）给出，不是费率项
    missing = [g for g, labels in modeled.items()
               if not labels and g != "其他项目费"]
    return {"modeled": modeled, "missing_groups": missing, "unmapped_keys": unmapped}


def official_items() -> list[str]:
    """官方全部费用项（扁平），用于报告/文档对齐。"""
    out = []
    for group, items in STRUCTURE.items():
        out.append(group)
        out.extend("  " + i for i in items)
    out.append("  安全文明施工费子项：" + "、".join(SAFETY_SUBITEMS))
    return out
