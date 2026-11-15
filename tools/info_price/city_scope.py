# -*- coding: utf-8 -*-
"""price_scope 四档 + 城市上级：CITY_市本级 / COUNTY_县区 / PROVINCE_全省 / UNKNOWN。
口径（Chief 2026-11-11）：
  - 全省单列行 → PROVINCE_全省
  - city 是县/区（含县级市，如 乐平市、浮梁县、昌江区）→ COUNTY_县区，parent=城市上级（设区市）
  - city 是 11 设区市之一 → CITY_市本级
  - 其余（含「分市·待核实」）→ UNKNOWN
A10 只允许 CITY_市本级（景德镇）；COUNTY 只能作参考单列；缺市本级价就报「无市本级价」，不许补位。
"""
import re, sys
sys.stdout.reconfigure(encoding="utf-8")
SETTINGS = ["南昌", "九江", "上饶", "抚州", "宜春", "吉安", "赣州", "景德镇", "萍乡", "新余", "鹰潭"]
# 县级市：虽以「市」结尾但属县区级
COUNTY_CITY = {"乐平", "瑞昌", "共青城", "德兴", "丰城", "樟树", "高安", "贵溪", "井冈山", "庐山", "南康", "龙南"}


def norm_city(city, parent=""):
    c = (city or "").strip()
    p = (parent or "").strip()
    if not c or c in ("分市·待核实", "分市待核实"):
        return "UNKNOWN", p
    if c in ("全省", "省"):
        return "PROVINCE_全省", ""
    base = c[:-1] if c.endswith("市") and len(c) > 2 else c
    if c in SETTINGS or (base in SETTINGS and c.endswith("市")):
        return "CITY_市本级", ""
    if base in COUNTY_CITY:
        return "COUNTY_县区", p or ""
    if c.endswith("县") or c.endswith("区"):
        return "COUNTY_县区", p or ""
    if c.endswith("市") and len(c) <= 4 and base not in SETTINGS:
        return "COUNTY_县区", p or ""      # 县级市
    return "UNKNOWN", p


if __name__ == "__main__":
    for c, p in [("景德镇", ""), ("浮梁县", "景德镇市"), ("乐平市", "景德镇市"), ("昌江区", "景德镇市"),
                 ("全省", ""), ("南昌", ""), ("分市·待核实", "上饶市"), ("", "")]:
        print("%-12s parent=%-8s -> %s" % (c, p or "-", norm_city(c, p)))
