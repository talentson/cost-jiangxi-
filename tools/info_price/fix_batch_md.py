# -*- coding: utf-8 -*-
"""修正预估 md 里 CITY_UNKNOWN 的表述（3728 含三类）。"""
import os, sys
sys.stdout.reconfigure(encoding="utf-8")
p = r"D:\dsh\计价软件\out\信息价\_gate\P6_整批重解析_影响预估.md"
s = open(p, encoding="utf-8").read()
s = s.replace("- `CITY_UNKNOWN` 全库 3,291 行，其中这批页贡献 **3728 行**；重解析后这些行会得到明确县区归属，**该数应显著下降**（降到 0 附近，除非仍有表头缺县区名）。",
              "- 城市未定类：这批页共 **3,728 行**（= `city='CITY_UNKNOWN'` 3,291 + 城市为空 + `分市·待核实`）；"
              "重解析后这些行会拿到明确县区名，**该数应降到接近 0**（除非某页表头缺县区名）。")
s = s.replace("合计 144 页。**样板可直接套 117 页**，另 27 页需 L4/L5 分支。",
              "合计 **144 页**（117 页 L3 + 27 页 L4）。**样板可直接套 117 页**；另 27 页带「备注」列，需先按 L4 分支跳过备注列再套同六步。")
open(p, "w", encoding="utf-8").write(s)
print("已修正 md")
print([l for l in open(p, encoding="utf-8") if "3,728" in l or "144 页" in l])
