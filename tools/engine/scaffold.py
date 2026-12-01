# -*- coding: utf-8 -*-
"""脚手架与超高换算：按规则选子目 + 按几何算工程量。

规则（江西 2017 定额说明）：
  · 砌筑物高度超过 1.2m 时可计脚手架
  · 脚手架工程量 = 墙面水平边线长度 × 砌筑高度（面积）
  · 亭廊综合脚手架 = 结构外围水平面积
  · 综合脚手架按「结构类型 + 檐高分档」选子目，工程量按建筑面积（100m²）
  · 超高：超过基准高度部分另按超高项目执行
"""
from __future__ import annotations

import os
import re
import sqlite3

ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out"))
DB = os.path.join(ROOT, "sjms_quota.sqlite")

# 综合脚手架檐高分档（m）
TIERS = [30, 50, 70, 90, 110, 130, 150]


def _rows(kw: str = "脚手架", book: str = "2017") -> list[tuple]:
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    try:
        return con.execute(
            "SELECT 子目编号, 子目名称, 子目单位, 基价 FROM quota_consum_full "
            "WHERE 册 LIKE ? AND 子目名称 LIKE ? GROUP BY 子目编号, 子目名称, 子目单位",
            ("%" + book + "%", "%" + kw + "%")).fetchall()
    finally:
        con.close()


def _tier_of(name: str) -> int | None:
    """从子目名里取檐高分档（如「框架结构(檐高m以内) 50」→ 50）。"""
    m = re.findall(r"(\d{2,3})\s*$", name.strip())
    if m:
        v = int(m[-1])
        if v in TIERS or 10 <= v <= 300:
            return v
    return None


def pick_comprehensive(structure: str, eave_h: float) -> dict:
    """按结构与檐高选综合脚手架子目（取覆盖该檐高的最小档）。"""
    cands = []
    for code, name, unit, base in _rows("综合脚手架"):
        if structure and structure not in name:
            continue
        t = _tier_of(name)
        if t is None:
            continue
        cands.append((t, code, name, unit, base))
    if not cands:
        return {"状态": "无匹配", "说明": "未找到综合脚手架子目（结构=%s）" % structure}
    cands.sort()
    hit = next((c for c in cands if c[0] >= eave_h), cands[-1])
    return {"状态": "OK", "子目": hit[1], "名称": hit[2], "单位": hit[3],
            "基价": hit[4], "檐高档": hit[0],
            "说明": "檐高 %.1fm → 取 %dm 以内档" % (eave_h, hit[0])}


def qty_area(area: float) -> dict:
    """综合脚手架：按建筑面积（清单 m²，定额 100m²）。"""
    q = float(area or 0) / 100.0
    return {"定额量": round(q, 6), "说明": "建筑面积 %.2f m² ÷ 100 = %.4f（定额单位 100m²）"
            % (area or 0, q)}


def qty_wall_face(length: float, height: float, both_sides: bool = False) -> dict:
    """外/里脚手架：墙面垂直投影面积 = 长 × 高（双面 ×2）。"""
    a = float(length or 0) * float(height or 0) * (2 if both_sides else 1)
    return {"面积": round(a, 3), "定额量": round(a / 100.0, 6),
            "说明": "%.2f m × %.2f m%s = %.2f m² ÷ 100"
                    % (length or 0, height or 0, " ×2" if both_sides else "", a)}


def qty_full_hall(room_area: float, clear_h: float) -> dict:
    """满堂脚手架：室内净面积，层高 >3.6m 才计（超 3.6m 部分另按增加层）。"""
    if clear_h <= 3.6:
        return {"定额量": 0.0, "说明": "层高 %.2fm ≤3.6m，不计满堂脚手架" % clear_h}
    extra = (clear_h - 3.6) / 1.2          # 每增 1.2m 计一个增加层
    return {"定额量": round(float(room_area or 0) / 100.0, 6),
            "增加层": round(extra, 3),
            "说明": "净面积 %.2f m² ÷100；层高 %.2fm，超 3.6m 部分 %.2f 个增加层"
                    % (room_area or 0, clear_h, extra)}


def over_height_formwork(base_area: float, floor_h: float, threshold: float = 3.6,
                         step: float = 1.0) -> dict:
    """超高模板：层高超过 3.6m 时，超高部分模板按「每增 1m」计。"""
    if floor_h <= threshold:
        return {"超高量": 0.0, "说明": "层高 %.2fm ≤ %.1fm，不计超高" % (floor_h, threshold)}
    n = (floor_h - threshold) / step
    return {"超高量": round(float(base_area or 0) * n, 3), "增加倍数": round(n, 3),
            "说明": "模板面积 %.2f m² × 超高 %.2f（%.2fm ÷ %.1fm）= %.2f m²·次"
                    % (base_area or 0, n, floor_h - threshold, step, (base_area or 0) * n)}


def verify() -> int:
    print("=== 校验 1：综合脚手架按檐高选档 ===")
    ok = bad = 0
    for h in (18, 30, 45, 60, 88, 120):
        r = pick_comprehensive("框架结构", h)
        good = r["状态"] == "OK" and r["檐高档"] >= h
        ok += 1 if good else 0
        bad += 0 if good else 1
        print("   檐高 %5.1f → %-6s %-42s %s"
              % (h, r.get("檐高档"), str(r.get("名称"))[:40], "✓" if good else "✗"))
    print("=== 校验 2：满堂脚手架层高门槛 ===")
    for h in (3.0, 3.6, 4.8, 6.0):
        r = qty_full_hall(500, h)
        print("   层高 %.1fm → 定额量 %s（%s）" % (h, r["定额量"], r["说明"]))
    print("=== 校验 3：超高模板倍数 ===")
    for h in (3.0, 3.6, 4.6, 5.6):
        r = over_height_formwork(100, h)
        print("   层高 %.1fm → 超高量 %s" % (h, r["超高量"]))
    print("选档通过 %d / %d" % (ok, ok + bad))
    return 0


if __name__ == "__main__":
    raise SystemExit(verify())
