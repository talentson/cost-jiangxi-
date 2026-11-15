# -*- coding: utf-8 -*-
"""只改表述：把「未覆盖 62 + 五档 65 + 归属不符 2」三数并列的分解写清（不动任何数值）。"""
import io
import os

WS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = os.path.join(WS, "out", "reports", "表05_合盛路_五个数_20261111.md")
s = io.open(P, encoding="utf-8").read()
edits = []

# 1 抬头 ④
old1 = "| ④ 未覆盖清单条数 | **62**；五档合计 **65** = 74 − 9 |"
new1 = ("| ④ 未覆盖清单条数 | **62**（含归属不符 2 条）+ 口径待核实 **3** 条 = 五档合计 **65** = 74 − 9 |")
if old1 in s:
    s = s.replace(old1, new1)
    edits.append("抬头④：" + new1)

# 2 五档表下加注
anchor = ("逐条见附表 `out\\projects\\real\\白改黑-合盛路\\out\\表-05_未匹配材料_合盛路.csv`"
          "（含 `归因档 / 下一步动作` 两列）与 `out\\信息价\\_gate\\表05_合盛路_未覆盖五档.json`。")
note = (anchor + "\n\n> **分解口径（勿混算）**：归属不符 **1** 条已含在未覆盖内；"
        "**3** 条口径待核实（`体积/口径待核实` 2 —— 抗裂贴、中砂；"
        "`本市无该档·单位不符（待核实）` 1 —— 生石灰）计入五档、不计入未覆盖；"
        "生石灰在五档里归 **单位跨量纲**（状态词说单位不符，就不该混进「无市本级价」）。"
        "故 **五档合计 63 + 可算 11 = 74**。旧恒等式「62 + 3 = 65 = 74 − 9」随石屑解除"
        "block 已失效（石屑进可算），引用前先看批次。")
if anchor in s and "分解口径（勿混算）" not in s:
    s = s.replace(anchor, note)
    edits.append("五档表下加分解注")

# 3 第十五节补一句
old3 = "- **分档变化**（176 → 216）："
new3 = ("- **两版分解方式不同，勿混算**：176 口径下 `未覆盖 61 + 归属不符 4 = 65` 成立；"
        "216 口径下 `未覆盖 62（含归属不符 2）+ 口径待核实 3 = 65`，"
        "因为新增 p108 材料改变了部分行的最近候选，`圆钉`、`标准砖` 不再落在被撤来源行上。\n"
        "- **分档变化**（176 → 216）：")
if old3 in s and "两版分解方式不同" not in s:
    s = s.replace(old3, new3, 1)
    edits.append("第十五节补分解差异句")

io.open(P, "w", encoding="utf-8", newline="\n").write(s)
for e in edits:
    print("改动：", e)
print("共 %d 处" % len(edits))
