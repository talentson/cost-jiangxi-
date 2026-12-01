# -*- coding: utf-8 -*-
"""清单项计量单位选项：同一清单名称在不同规范/项目下可能有多个可选单位。

数据来源 `gbq4_library.bill_item`（2004/2008/2013 等多版清单规范）：
    矩形梁 → m3 / m3/根 / m2
    矩形柱 → m3 / m3/根 / m3根 / m2
    大型机械设备进出场及安拆 → 台次 / 项 / 台·次

用途：编制预算清单时可选择单位；选了不同单位，工程量口径与换算系数不同，必须留痕。
"""
from __future__ import annotations

import os
import re
import sqlite3

ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out"))
LIB = os.path.join(ROOT, "gbq4_library.sqlite")

# 自然单位 ↔ 扩大单位（用于定额换算提示）
NATURAL_VS_EXPANDED = {
    "m": ("m", 1.0), "m2": ("m2", 1.0), "m3": ("m3", 1.0), "t": ("t", 1.0),
    "100m": ("m", 100.0), "100m2": ("m2", 100.0), "100m3": ("m3", 100.0), "10m": ("m", 10.0),
    "10m2": ("m2", 10.0), "10m3": ("m3", 10.0), "10t": ("t", 10.0),
}


def _norm(name: str) -> str:
    t = re.sub(r"[（(][^）)]{0,20}[)）]", "", str(name or ""))
    return re.sub(r"[\s　]+", "", t)


def lookup_units(bill_name: str, lib: str = LIB) -> list[dict]:
    """查某清单名称在历史清单库里用过的计量单位（含所属规范与计量规则）。"""
    if not os.path.isfile(lib):
        return []
    con = sqlite3.connect(f"file:{lib}?mode=ro", uri=True)
    try:
        rows = con.execute(
            "SELECT lib, code, unit, ifnull(rule,'') FROM bill_item WHERE name=?", (bill_name,)
        ).fetchall()
        if not rows:
            # 退一步：去括号后模糊
            rows = con.execute(
                "SELECT lib, code, unit, ifnull(rule,'') FROM bill_item WHERE name LIKE ? LIMIT 200",
                ("%" + bill_name[:6] + "%",)).fetchall()
    finally:
        con.close()
    out, seen = [], set()
    for lb, code, unit, rule in rows:
        u = (unit or "").strip()
        if not u or (u, lb) in seen:
            continue
        seen.add((u, lb))
        out.append({"单位": u, "规范": str(lb)[:26], "编码": code,
                    "计量规则": str(rule)[:60],
                    "类型": "扩大单位" if re.match(r"^\d+", u) else (
                        "复合单位" if any(c in u for c in "/·") else "自然单位")})
    out.sort(key=lambda x: (x["类型"] != "自然单位", x["规范"]))
    return out


def unit_info(unit: str) -> dict:
    """单位属性：是否扩大单位、基本单位、系数。"""
    u = str(unit or "").strip()
    if u in NATURAL_VS_EXPANDED:
        base, fac = NATURAL_VS_EXPANDED[u]
        return {"单位": u, "基本单位": base, "系数": fac,
                "类型": "扩大单位" if fac != 1.0 else "自然单位"}
    m = re.match(r"^(\d+(?:\.\d+)?)\s*([a-zA-Z²³]+)$", u)
    if m:
        return {"单位": u, "基本单位": m.group(2), "系数": float(m.group(1)),
                "类型": "扩大单位"}
    # 复合单位：「m3/根」「台·次」「系统/所」——斜杠/间隔号前是口径基准
    if "/" in u or "·" in u:
        base = re.split(r"[/·]", u)[0].strip()
        return {"单位": u, "基本单位": base, "系数": 1.0,
                "类型": "复合单位", "需换算系数": True,
                "说明": "「%s」为二选一/组合单位，选计数口径时需给出「每 %s 对应多少 %s」"
                        % (u, u.split("/")[-1] if "/" in u else u, base)}
    return {"单位": u, "基本单位": u, "系数": 1.0, "类型": "自然单位"}


def convert_qty(qty: float, from_unit: str, to_unit: str) -> dict:
    """自然单位 ↔ 扩大单位换算。"""
    a, b = unit_info(from_unit), unit_info(to_unit)
    if a["基本单位"] != b["基本单位"]:
        return {"换算量": None, "说明": "基本单位不同（%s≠%s），需按设计换算"
                % (a["基本单位"], b["基本单位"])}
    q = float(qty or 0) * a["系数"] / b["系数"]
    return {"换算量": round(q, 6),
            "说明": "%g%s（%g%s）× %.4g ÷ %.4g = %g%s"
                    % (qty or 0, from_unit, qty or 0, a["基本单位"],
                       a["系数"], b["系数"], q, to_unit)}


def main() -> int:
    for name in ("矩形梁", "大型机械设备进出场及安拆", "现浇混凝土矩形梁"):
        us = lookup_units(name)
        print("=== %s（%d 个可选单位）" % (name, len(us)))
        for u in us[:5]:
            print("   %-10s %-8s %-26s %s" % (u["单位"], u["类型"], u["规范"], u["计量规则"][:30]))
    print("=== 换算 ===")
    print("  ", convert_qty(250, "m2", "100m2"))
    print("  ", convert_qty(3.5, "100m2", "m2"))
    print("  ", convert_qty(10, "m3", "t"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
