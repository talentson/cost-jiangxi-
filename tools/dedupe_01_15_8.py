# -*- coding: utf-8 -*-
"""01 文档去重：把 §15.8 的 17 册明细表移到唯一事实源 §20.1，保留结论与差异分析。"""
import re

P = r"D:\dsh\计价软件\01-广联达数据格式.md"
lines = open(P, encoding="utf-8").read().split("\n")

i158 = next(i for i, s in enumerate(lines) if s.startswith("### 15.8"))
i159 = next(i for i, s in enumerate(lines) if s.startswith("### 15.9"))

new_body = [
    "### 15.8 2017 全库校验（**明细表已移到唯一事实源 §20.1**）",
    "",
    "> 为避免「一个文档一个数」，本节原 17 册明细表已删除，**统一以 §20.1 的 20 册表为准**",
    "> （含 sjms 同编号重合率 / 可补价率 / 名称一致率，并与 `05-数据底座与三库关系.md` 的条数口径对齐）。",
    "> 结论数字不变：子目条数吻合 **14/17**、工作内容 **16/17**、材料条数 **13/17**（分母 = 17 个带 `校验.html` 的分册 × 4 项中的对应项）。",
    "> 机器可读明细：`out\\2017各册校验.md` / `out\\2017各册校验.csv`（20 册）。",
    "",
    "**差异分析（待核实，随 §20.1 一并看）**",
    "- `−205 / −236`（房建 2017、装饰 2004）：两册都有加密的 `子目索引.IndexEx`（解压后 183,582 B，比明文 `.Index` 的 172,627 B 多 10,955 B），差额很可能就在里面 → **待 `.IndexEx` 可读才能定**",
    "- `+5 / +3 / +1`（人防 2013）：实测比元数据**多**，疑为重复记录或元数据统计口径不同，非解析错误（解析按序消费整文件无残字节）",
    "- `文物 −3`、`园林养护 −2`、`装饰 2004 −1`：材料索引差 1–3 条，量级上属「未被引用的材料」统计口径差异，不影响子目解析",
    "",
]
out = lines[:i158] + new_body + lines[i159:]
open(P, "w", encoding="utf-8", newline="").write("\n".join(out))
print("15.8: 原 %d 行 → 新 %d 行；文件 %d → %d 行" % (i159 - i158, len(new_body), len(lines), len(out)))

# 校验所有 §N 引用目标存在
txt = "\n".join(out)
heads = {int(m.group(1)): m.group(2) for m in re.finditer(r"^## (\d+)\.\s*(.*)$", txt, re.M)}
print("章数 =", len(heads), " 序列连续 =", sorted(heads) == list(range(len(heads))))
refs = sorted(set(int(x) for x in re.findall(r"§(\d+)", txt)))
print("被引用的章号 =", refs)
print("越界引用 =", [r for r in refs if r not in heads])
