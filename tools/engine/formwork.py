# -*- coding: utf-8 -*-
"""模板工程量换算：按构件几何算「接触面积 / 混凝土体积」系数，再乘体积得模板量。

依据：模板工程量按**模板与混凝土的接触面积**（m2）计算，混凝土按体积（m3）计量。
两者关系由构件截面几何决定，不需要经验系数：
    矩形梁   S/V = (2h + b) / (b·h)         （两侧 + 底面，不含顶面）
    矩形柱   S/V = 2(b + h) / (b·h)         （四周）
    板       S/V = 1 / t                     （底面；上表面不支模）
    墙       S/V = 2 / t                     （双面）
    基础     S/V = 按形式（见 rect_footing）
校验：常规截面算出的系数应落在工程常识区间（梁 7–12、板 6–12、柱 8–16、墙 10–25）。
"""
from __future__ import annotations


def rect_beam(b: float, h: float) -> dict:
    """矩形梁：b 宽、h 高（m）。S/V = (2h + b)/(b·h)。"""
    if b <= 0 or h <= 0:
        return {"系数": None, "说明": "尺寸非法"}
    r = (2 * h + b) / (b * h)
    return {"系数": round(r, 3), "说明": "梁 b=%.3f h=%.3f → (2h+b)/(b·h)" % (b, h),
            "常识区间": "7–12"}


def rect_column(b: float, h: float) -> dict:
    """矩形柱：四周支模。S/V = 2(b+h)/(b·h)。"""
    if b <= 0 or h <= 0:
        return {"系数": None, "说明": "尺寸非法"}
    r = 2 * (b + h) / (b * h)
    return {"系数": round(r, 3), "说明": "柱 b=%.3f h=%.3f → 2(b+h)/(b·h)" % (b, h),
            "常识区间": "8–16"}


def slab(t: float) -> dict:
    """板：仅底面支模。S/V = 1/t。"""
    if t <= 0:
        return {"系数": None, "说明": "厚度非法"}
    return {"系数": round(1.0 / t, 3), "说明": "板厚 %.3f m → 1/t" % t, "常识区间": "6–12"}


def wall(t: float) -> dict:
    """墙：双面支模。S/V = 2/t。"""
    if t <= 0:
        return {"系数": None, "说明": "厚度非法"}
    return {"系数": round(2.0 / t, 3), "说明": "墙厚 %.3f m → 2/t" % t, "常识区间": "10–25"}


def rect_footing(L: float, W: float, H: float, side: bool = True) -> dict:
    """矩形独立基础：bottom + 四周（side=True）。"""
    if min(L, W, H) <= 0:
        return {"系数": None, "说明": "尺寸非法"}
    vol = L * W * H
    area = L * W + (2 * (L + W) * H if side else 0)
    return {"系数": round(area / vol, 3),
            "说明": "基础 %.2f×%.2f×%.2f → S/V" % (L, W, H), "常识区间": "3–8"}


def formwork_qty(concrete_qty: float, kind: str, **dims) -> dict:
    """按构件类型算模板工程量（m2）。"""
    fn = {"梁": rect_beam, "柱": rect_column, "板": slab, "墙": wall, "基础": rect_footing}.get(kind)
    if not fn:
        return {"模板量": None, "说明": "未知构件类型 %s" % kind}
    r = fn(**dims)
    if not r.get("系数"):
        return {"模板量": None, "说明": r.get("说明")}
    q = round(float(concrete_qty or 0) * r["系数"], 3)
    return {"模板量": q, "系数": r["系数"],
            "说明": "%g m3 × %.3f = %.3f m2（%s）"
                    % (concrete_qty or 0, r["系数"], q, r["说明"])}


def verify() -> int:
    print("=== 模板含量系数校验（对常识区间）===")
    cases = [
        ("梁", {"b": 0.25, "h": 0.5}, (7, 12)),
        ("梁", {"b": 0.3, "h": 0.7}, (7, 12)),
        ("柱", {"b": 0.5, "h": 0.5}, (8, 16)),
        ("柱", {"b": 0.4, "h": 0.6}, (8, 16)),
        ("板", {"t": 0.12}, (6, 12)),
        ("板", {"t": 0.10}, (6, 12)),
        ("墙", {"t": 0.2}, (10, 25)),
        ("基础", {"L": 2.0, "W": 2.0, "H": 0.5}, (3, 8)),
    ]
    ok = bad = 0
    for kind, dims, (lo, hi) in cases:
        r = formwork_qty(1.0, kind, **dims)
        v = r.get("系数") or 0
        good = lo <= v <= hi
        ok += 1 if good else 0
        bad += 0 if good else 1
        print("   %-2s %-22s 系数 %6.3f 区间[%g,%g] %s"
              % (kind, str(dims), v, lo, hi, "✓" if good else "✗"))
    print("   通过 %d / %d" % (ok, ok + bad))
    return 0


if __name__ == "__main__":
    raise SystemExit(verify())
