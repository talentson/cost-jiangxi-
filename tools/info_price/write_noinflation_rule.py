# -*- coding: utf-8 -*-
"""把「分母放大不许刷分」的三条规矩写进事实表 §2.3 与 P6 段。"""
import os, sys
sys.stdout.reconfigure(encoding="utf-8")
FT = r"D:\dsh\计价软件\00-协作协议与口径事实表.md"
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
rule = """
- **分母放大不许刷分（2026-11-12 定，L3/L4 整批重解析前置规矩）**：
  1. 准入判定**一律用重解析前的分母与分子**（2021 八期 58,267 / 1,945）作基线，不许用重解析后的新分母重算期级硬错误率去判 PENDING/VERIFIED；
  2. 重解析后另算一套「**新行上的硬错误率**」（分子也在新行上重查），两套**并列披露**，不许一套替代另一套；
  3. `≈62,574` 只是估算**上界**，任何对外数字必须来自实跑，不许引用估算值。
"""
s = open(FT, encoding="utf-8").read()
if "分母放大不许刷分" not in s:
    anchor = "- 若某期 `hard_pct` 与年汇总不一致，说明分子混入了 H5 —— 以本条定义为准重算"
    s = s.replace(anchor, anchor + "\n" + rule.strip())
    open(FT, "w", encoding="utf-8").write(s)
print("事实表 §2.3：", "OK" if "分母放大不许刷分" in open(FT, encoding="utf-8").read() else "FAIL")

p = os.path.join(GATE, "P6_三页试点.md")
s2 = open(p, encoding="utf-8").read()
add = """
## 六、前置规矩（重解析不得刷分）

1. 准入判定用**重解析前**的分母/分子（58,267 / 1,945）作基线；
2. 重解析后另算「新行上的硬错误率」，两套并列，不许互相替代；
3. 62,574 是估算上界，对外只用实跑值。
"""
if "前置规矩" not in s2:
    open(p, "w", encoding="utf-8").write(s2 + add)
print("试点 md：", "OK" if "前置规矩" in open(p, encoding="utf-8").read() else "FAIL")
