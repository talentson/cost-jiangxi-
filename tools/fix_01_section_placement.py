# -*- coding: utf-8 -*-
"""① 把误嵌进 §21 的 §20.6 移回 §20.5 之后；② 修正 §22.2 两处过度表述。"""
import re

P = r"D:\dsh\计价软件\01-广联达数据格式.md"
L = open(P, encoding="utf-8").read().split("\n")

# ---- ① 搬移 ----
i206 = next(i for i, s in enumerate(L) if s.startswith("### 20.6"))
i21 = next(i for i, s in enumerate(L) if s.startswith("## 21."))
i22 = next(i for i, s in enumerate(L) if s.startswith("## 22."))
assert i206 > i21, "§20.6 不在 §21 之后，无需搬移"
block = L[i206:i22]
rest = L[:i206] + L[i22:]
i21b = next(i for i, s in enumerate(rest) if s.startswith("## 21."))
L = rest[:i21b] + block + rest[i21b:]

# ---- ② 修正两处表述 ----
t = "\n".join(L)
fixes = [
 ("- **取费字典 37 基名 → 命中 27**。未命中的 10 个是 `Norm*`（8）+ `ConstructMeasure` + `NormOther`，**正是标注为「推定/待确认」的那批**——独立佐证它们不该当已知项用。",
  "- **取费字典 37 基名 → 精确单串命中 27**。未命中的 10 个精确名单是：`NormLabor`/`NormMaterial`/`NormMachine`/`NormPrimaryMaterial`/`NormEquipment`/`NormOverhead`/`NormProfit`/`NormOther`、`ConstructMeasure`、`WinterMonsoonConstructFee`。\n"
  "  **这 10 个并非不存在**：逐个实测 `XxxRate` 与 `XxxAmount` **全部存在**，缺的只是「基名字段」本身（基数取自父项）。\n"
  "  → 正确表述是「无独立基数字段、基数依赖父项」，**不能**写成「未启用/不属于取费模型」；这批与引擎标「推定/待确认」重合，仍不得当已知项用。"),
 ("未命中的 22 个分两类：① 金额/费率子表（`BQItemRate`/`BQItemAmount`/`MeasureItemRate` 等）在流里以**字段名**出现而非表引用；② `ZGCL`/`ZYCL`/`XPSCL`/`FBRCL`/`CBRCL` 是**库表**、不属于工程文件。",
  "未命中的 **22 个，全名与短名 token 计数**逐个实测**均为 0 次（不是「以字段名形式出现」——初版这句已更正）**：\n"
  "① 金额/费率子表（`BQItemRate`/`BQItemAmount`/`MeasureItemRate`/`NormItemInfo` 等）在模板工程里**没有任何实例数据**；流里出现的是**父表的 `.Amount`/`.Rate` 字段**（实测 `FBFX:BQItemTitle.Amount` 16 次、`CSXM:MeasureItem.Amount` 4 次，而 `FBFX:BQItem.Amount` 为 0）；\n"
  "② `ZGCL`/`ZYCL`/`XPSCL`/`FBRCL`/`CBRCL` 是**库表**，本就不属于工程文件。\n"
  "→ 结论只能写「**模板工程未启用、待真实工程样本**」，**不得判字段不存在**。"),
]
miss = []
for a, b in fixes:
    if a not in t:
        miss.append(a[:40])
    t = t.replace(a, b, 1)
open(P, "w", encoding="utf-8", newline="").write(t)

print("未命中替换:", miss if miss else "无")
lines = t.split("\n")
heads = [(i + 1, s) for i, s in enumerate(lines) if s.startswith("## ") or re.match(r"^### 2[0-2]\.", s)]
print("行数 =", len(lines))
for n, s in heads[-10:]:
    print("  %5d  %s" % (n, s[:76]))
nums = [int(re.match(r"## (\d+)\.", s).group(1)) for _, s in heads if s.startswith("## ")]
print("章号连续:", nums == list(range(len(nums))), "章数:", len(nums))
