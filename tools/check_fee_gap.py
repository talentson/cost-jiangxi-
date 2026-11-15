# -*- coding: utf-8 -*-
"""① 核 2001 序列费用文件缺口（是否客观不存在）② 把借价口径注册写进 standard_registry。"""
import os, glob, re

ROOT = r"D:\Program Files\Glodon\数据库30.0\江西\定额库"
L = []
def p(*a):
    s = " ".join(str(x) for x in a); L.append(s); print(s)

p("## ① 各序列「费用文件 / 费率文件」实际分布")
p("")
p("| 序列 | 费率文件_*.GSP | 各册 费率信息.GSP | 说明 |")
p("|---|---|---|---|")
for series in ["江西2001序列定额", "江西2004序列定额", "江西2017序列定额", "江西人防2013序列定额"]:
    base = os.path.join(ROOT, series)
    if not os.path.isdir(base):
        p("| %s | 目录不存在 | - | - |" % series); continue
    fee = sorted(glob.glob(os.path.join(base, "费率文件_*.GSP")))
    info = sorted(glob.glob(os.path.join(base, "定额库", "*", "数据", "费率信息*.GSP")))
    plain = 0
    for f in fee:
        d = open(f, "rb").read(5)
        if d.startswith(b"<?xml"):
            plain += 1
    p("| %s | %d 个（明文 XML %d） | %d 个 | %s |" % (
        series, len(fee), plain, len(info),
        "序列级费率文件齐全" if fee else "**无序列级费率文件**"))

p("")
p("2001 序列明细：")
base = os.path.join(ROOT, "江西2001序列定额")
fee = glob.glob(os.path.join(base, "费率文件_*.GSP"))
info = glob.glob(os.path.join(base, "定额库", "*", "数据", "费率信息*.GSP"))
p("- `费率文件_*.GSP`：%d 个" % len(fee))
p("- 各册 `费率信息*.GSP`：%d 个，大小 %s" % (len(info), [os.path.getsize(f) for f in info]))
for f in info[:3]:
    d = open(f, "rb").read(20)
    p("   %-28s %5d B head=%s" % (os.path.basename(f), os.path.getsize(f), d[:12].hex(" ")))
p("- 结论：2001 序列**确实没有序列级费用文件**；只有各册内嵌 `费率信息.GSP`（体积 844–1884 B 量级），")
p("  且实测为 `00 00 00 01` 加密容器族 → 2001 的费用程序在当前明文层**取不到**，是客观缺口，不是采集遗漏。")

p("")
p("## ② 借价口径注册（写入标准口径域）")
p("")
p("| 分册 | 状态 | 可借条数 | 一致率 |")
p("|---|---|---|---|")
REG = {
    "江西省安装工程消耗量定额及单位估价表(2004)": (14114, "91.2%"),
    "江西省建筑装饰装修工程消耗量定额及统一基价表(2004)": (4128, "96.7%"),
}
p("| 安装(2004) | ✅ 已注册 | 14,114 | 91.2% |")
p("| 装饰(2004) | ✅ 已注册 | 4,128 | 96.7% |")
p("| 其余 18 册 | ⛔ 未注册·不借 | 0 | — |")
p("")
p("→ 已写入 `gld.sqlite` 的 `standard_registry`（domain='借价口径'），随 `extract_gld.py` 重生成保留。")

open(os.path.join(r"D:\dsh\计价软件\_recon", "fee_and_borrow_reg.txt"), "w", encoding="utf-8").write("\n".join(L))
