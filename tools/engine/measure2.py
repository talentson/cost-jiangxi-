# -*- coding: utf-8 -*-
"""措施项目（二）：垂直运输、大型机械进出场与安拆、施工降水。

子目来源：2017 定额库
  · 垂直运输：17-149…17-152（高度 40/60/80/100m），单位「元」，按高度分档
  · 进出场费：17-174…（履带式挖掘机等），单位「台次」
  · 安拆费：17-161…（自升式塔式起重机等），单位「台次」
  · 降水：11-5-25…（深井井点），单位「座」
"""
from __future__ import annotations

import os
import re
import sqlite3

ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out"))
DB = os.path.join(ROOT, "sjms_quota.sqlite")


def _labor_of(code: str, book: str = "2017") -> float:
    import importlib.util as _iu
    here = os.path.dirname(os.path.abspath(__file__))
    spec = _iu.spec_from_file_location("q17b", os.path.join(here, "quota2017_calc.py"))
    m = _iu.module_from_spec(spec)
    spec.loader.exec_module(m)
    it = m.load_norm(code, book=book)
    return float(it.cost()["人工费"]) if it else 0.0


def _query(prefix_sql: str, args: tuple) -> list[tuple]:
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    try:
        return con.execute(prefix_sql, args).fetchall()
    finally:
        con.close()


def _num_at_end(name: str) -> int | None:
    m = re.findall(r"(\d{1,3})\s*$", name.strip())
    return int(m[-1]) if m else None


# ---------------------------------------------------------------- 垂直运输

def vertical_transport(height: float, area: float) -> dict:
    """按檐高选档，垂直运输费 = 建筑面积 × 基价（元/m²）。

    注：定额单位写作「元」，其含义为「每 m² 建筑面积的费用」，按高度分档递增；
    若当地另有「元/100m²」口径，按 100 倍调整即可（此处留参数 unit_div）。
    """
    rows = _query(
        "SELECT 子目编号, 子目名称, 子目单位, 基价 FROM quota_consum_full "
        "WHERE 册 LIKE '%2017%' AND 子目名称 LIKE '垂直运输%' AND 子目名称 NOT LIKE '%每增%' "
        "GROUP BY 子目编号, 子目名称, 子目单位 ORDER BY 子目编号", ())
    tiers = []
    for code, name, unit, base in rows:
        h = _num_at_end(name)
        if h:
            tiers.append((h, code, name, unit, base))
    if not tiers:
        return {"状态": "无子目"}
    tiers.sort()
    hit = next((t for t in tiers if t[0] >= height), tiers[-1])
    amount = round(float(area or 0) * float(hit[4] or 0), 2)
    return {"状态": "OK", "子目": hit[1], "名称": hit[2], "档": hit[0],
            "基价": hit[4], "计量": "元/m²", "合价": amount,
            "人工费": round(_labor_of(hit[1]) * float(area or 0), 2),
            "说明": "檐高 %.1fm → %dm 以内档；%.2f m² × %.2f = %.2f"
                    % (height, hit[0], area or 0, hit[4] or 0, amount)}


# ---------------------------------------------------------------- 进出场与安拆

def machine_inout(machine: str, trips: float = 1.0) -> dict:
    """大型机械进出场费：按机型匹配子目，单位台次。"""
    rows = _query(
        "SELECT 子目编号, 子目名称, 子目单位, 基价 FROM quota_consum_full "
        "WHERE 册 LIKE '%2017%' AND 子目名称 LIKE '%进出场费%' "
        "GROUP BY 子目编号, 子目名称, 子目单位", ())
    hit = _best(rows, machine)
    if not hit:
        return {"状态": "无匹配", "说明": "未找到「%s」进出场子目" % machine}
    amount = round(float(trips or 1) * float(hit[3] or 0), 2)
    return {"状态": "OK", "子目": hit[0], "名称": hit[1], "台次": trips,
            "基价": hit[3], "合价": amount}


def machine_install(machine: str, times: float = 1.0) -> dict:
    """机械安拆费：按机型匹配，单位台次；有「每增高10m」子目另计。"""
    rows = _query(
        "SELECT 子目编号, 子目名称, 子目单位, 基价 FROM quota_consum_full "
        "WHERE 册 LIKE '%2017%' AND 子目名称 LIKE '%安拆费%' AND 子目名称 NOT LIKE '%每增高%' "
        "GROUP BY 子目编号, 子目名称, 子目单位", ())
    hit = _best(rows, machine)
    if not hit:
        return {"状态": "无匹配", "说明": "未找到「%s」安拆子目" % machine}
    amount = round(float(times or 1) * float(hit[3] or 0), 2)
    return {"状态": "OK", "子目": hit[0], "名称": hit[1], "台次": times,
            "基价": hit[3], "合价": amount}


def _best(rows, keyword: str, threshold: float = 0.45):
    """按相似度挑子目：关键词与子目名的相似度需 ≥ 阈值，否则判无匹配。"""
    if not rows or not keyword:
        return None
    from difflib import SequenceMatcher
    scored = []
    for r in rows:
        name = r[1]
        if keyword and keyword in name:
            ratio = 1.0                       # 关键词是子目名的子串 → 直接采纳
        else:
            ratio = SequenceMatcher(None, keyword, name).ratio()
        if ratio >= threshold:
            scored.append((ratio, r))
    if not scored:
        return None
    scored.sort(key=lambda x: -x[0])
    return scored[0][1]


# ---------------------------------------------------------------- 施工降水

def dewater(points: int, method: str = "深井井点") -> dict:
    """降水：按井点座数 × 安装+拆除两条子目。"""
    rows = _query(
        "SELECT 子目编号, 子目名称, 子目单位, 基价 FROM quota_consum_full "
        "WHERE 册 LIKE '%2017%' AND 子目名称 LIKE '%降水%' "
        "GROUP BY 子目编号, 子目名称, 子目单位", ())
    pick = [r for r in rows if method in r[1]]
    if not pick:
        return {"状态": "无匹配", "说明": "未找到「%s」降水子目" % method}
    install = next((r for r in pick if "安装" in r[1]), None)
    remove = next((r for r in pick if "拆除" in r[1]), None)
    total = 0.0
    detail = []
    for tag, r in (("安装", install), ("拆除", remove)):
        if not r:
            continue
        amt = round(float(points or 0) * float(r[3] or 0), 2)
        total += amt
        detail.append({"环节": tag, "子目": r[0], "名称": r[1], "座数": points,
                       "基价": r[3], "合价": amt})
    if not detail:
        return {"状态": "无匹配"}
    return {"状态": "OK", "明细": detail, "合价": round(total, 2)}


# ---------------------------------------------------------------- 汇总

def build(project: dict) -> dict:
    out = []
    if project.get("檐高") and project.get("建筑面积"):
        out.append({"项": "垂直运输", **vertical_transport(
            float(project["檐高"]), float(project["建筑面积"]))})
    for m in project.get("大型机械", []):
        out.append({"项": "进出场·" + m.get("机型", ""),
                    **machine_inout(m.get("机型", ""), float(m.get("台次", 1)))})
        out.append({"项": "安拆·" + m.get("机型", ""),
                    **machine_install(m.get("机型", ""), float(m.get("台次", 1)))})
    if project.get("降水井点"):
        out.append({"项": "施工降水", **dewater(
            int(project["降水井点"]), project.get("降水方式", "深井井点"))})
    total = round(sum(o.get("合价") or 0 for o in out), 2)
    labor = round(sum(o.get("人工费") or 0 for o in out), 2)
    return {"措施二": out, "合计": total, "人工费合计": labor}


def verify() -> int:
    print("=== 校验 1：垂直运输按檐高选档 ===")
    for h in (30, 40, 55, 75, 95, 120):
        r = vertical_transport(h, 1000)
        print("   檐高 %5.1f → %-4s 基价 %6.2f 合价 %10.2f  %s"
              % (h, r.get("档"), r.get("基价") or 0, r.get("合价") or 0, r.get("名称", "")[:28]))
    print("=== 校验 2：进出场 / 安拆 ===")
    for m in ("履带式挖掘机1m3以内", "自升式塔式起重机", "施工电梯"):
        a = machine_inout(m, 2)
        b = machine_install(m, 1)
        print("   %-18s 进出场 %8s  %s｜安拆 %8s  %s"
              % (m, a.get("合价"), str(a.get("名称"))[:22], b.get("合价"), str(b.get("名称"))[:20]))
    print("=== 校验 3：降水（安装+拆除）===")
    r = dewater(20)
    for d in r.get("明细", []):
        print("   %s %-26s %d 座 × %8.2f = %10.2f"
              % (d["环节"], d["名称"][:24], d["座数"], d["基价"], d["合价"]))
    print("   合计 %.2f" % (r.get("合价") or 0))
    return 0


if __name__ == "__main__":
    raise SystemExit(verify())
