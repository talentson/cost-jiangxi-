# -*- coding: utf-8 -*-
"""`tax_policy` 自测：设计稿 §2.5 的四条验收 + 三态判定。

跑法：`.venv/Scripts/python.exe -B -X utf8 tools/engine/selftest_tax_policy.py`
退出码：0=全部通过；1=有断言失败（逐条打印）。
"""
from __future__ import annotations

import sys
from decimal import Decimal as D
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from tax_policy import compute_vat, resolve_policy, total_state  # noqa: E402

FAILS: list[str] = []


def chk(name: str, got, want, tol="0.01") -> None:
    if isinstance(got, D) and isinstance(want, str):
        want = D(want)
    ok = abs(got - want) <= D(tol) if isinstance(got, D) else got == want
    print(("PASS " if ok else "FAIL ") + f"{name}: got={got} want={want}")
    if not ok:
        FAILS.append(name)


# ---- 1) 样例 D：2024 一般计税，市区 ----
d = compute_vat(regime="2024", tax_method="一般计税", on="2026-03-01",
                division="20698.00", measures="951.16", other="5000")
chk("样例D 税率", d["rate"], "9")
chk("样例D 增值税", d["vat"], "2398.42")
chk("样例D 总造价", d["total"], "29047.58")

# ---- 2) 样例 E：2024 简易计税，市区（3%+0.36） ----
e = compute_vat(regime="2024", tax_method="简易计税", on="2026-03-01", location="市区",
                division="20641.00", measures="951.16", other="5000")
chk("样例E 税率", e["rate"], "3.36")
chk("样例E 增值税", e["vat"], "893.50")
chk("样例E 总造价", e["total"], "27485.66")

# ---- 3) 2013 口径：进项税单列抵扣（03 §3.2 税金验证 52,138.80×9%=4,692.49） ----
legacy = compute_vat(
    regime="2013", tax_method="一般计税", on="2026-03-01",
    legacy_items={"direct": "38947.60", "unit_measures": "2000", "total_measures": "4000",
                  "other": "5000", "fees": "2191.20", "input_tax": "0"},
)
chk("2013 税基", legacy["base"], "52138.80")
chk("2013 税金", legacy["vat"], "4692.49")
chk("2013 总造价", legacy["total"], "56831.29")

# ---- 4) 税率参数化：同一税基 26,649.16 在 11/10/9% 三档各出一组数 ----
rows = []
for on, want_rate, want_vat in (("2016-06-01", "11", "2931.41"),
                                ("2018-06-01", "10", "2664.92"),
                                ("2019-06-01", "9", "2398.42")):
    r = compute_vat(regime="2024", tax_method="一般计税", on=on,
                    division="20698.00", measures="951.16", other="5000")
    chk(f"税率{on}", r["rate"], want_rate)
    chk(f"增值税{on}", r["vat"], want_vat)
    rows.append(r["vat"])
chk("三档互不相等", str(len(set(rows))), "3")

# ---- 5) 反证：写死 9% 的实现会在这里红（11% 生效日必须不是 2398.42） ----
hard = compute_vat(regime="2024", tax_method="一般计税", on="2016-06-01",
                   division="20698.00", measures="951.16", other="5000")
chk("反证·11%档不得等于9%结果", str(hard["vat"] != D("2398.42")), "True")

# ---- 6) 总造价三态 ----
s1 = total_state("29047.58", "26649.16", "9")
chk("三态·未下浮", s1["state"], "NO_DISCOUNT")
s2 = total_state("27449.96", "26649.16", "9", registered_discount="0.945")
chk("三态·命中已登记0.945", s2["state"], "DISCOUNT_APPLIED")
chk("三态·0.945依据待核实", s2.get("basis"), "待核实")
s3 = total_state("28000.00", "26649.16", "9", registered_discount="0.945")
chk("三态·未解释", s3["state"], "DISCOUNT_UNEXPLAINED")

# ---- 7) 2013 简易：附加并入、管理费修正因子 ----
p = resolve_policy("2013", "简易计税", "2026-03-01")
chk("2013简易 管理费×1.0217", str(p.mgmt_multiplier), "1.0217")
r = compute_vat(regime="2013", tax_method="简易计税", on="2026-03-01", location="县城镇",
                legacy_items={"direct": "10000", "input_tax": "0"})
chk("2013简易 县城镇 3.30%", r["rate"], "3.30")

# ---- 8) 政策缺档 = 显式失败 ----
try:
    resolve_policy("2024", "一般计税", "2015-01-01")
    print("FAIL 缺档应显式报错")
    FAILS.append("缺档应显式报错")
except LookupError:
    print("PASS 缺档显式报错")

print()
if FAILS:
    print(f"RESULT=FAIL 失败 {len(FAILS)} 条：{FAILS}")
    sys.exit(1)
print("RESULT=PASS")
