# -*- coding: utf-8 -*-
"""待询价材料的「参考价建议」：从信息价库里找最接近的替代材料，按相似度给出参考价。

严格限制：
  · 只给「参考价」，不自动写入补价表；
  · 相似度 <55 不给建议（宁缺不猜）；
  · 每条建议都注明来源材料名、单位、期次，供人工核对。
"""
from __future__ import annotations

import importlib.util
import os
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, r"D:/dsh/计价软件/_pylibs2")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(HERE)), "out"))
IPDB = os.path.join(ROOT, "信息价", "info_price.sqlite")

# 人工别名（仅列确定同义的）
ALIAS = {
    "机油": ("润滑油", "机械油"),
    "黄油钙基脂": ("钙基润滑脂", "润滑脂"),
    "道木": ("枕木", "方木"),
    "平垫铁(综合)": ("垫铁",),
    "斜垫铁": ("垫铁",),
    "低碳钢焊条": ("电焊条", "焊条"),
    "黄铜板": ("铜板",),
    "石棉橡胶板": ("橡胶板", "石棉板"),
    "四氟乙烯塑料薄膜": ("塑料薄膜",),
    "乙炔气": ("乙炔",),
    "氧气": ("氧气",),
    "碳钢气焊条": ("气焊条",),
    "黑铅粉": ("石墨粉",),
    "铅油(厚漆)": ("厚漆", "油漆"),
}


def _ip_index():
    if not os.path.isfile(IPDB):
        return [], {}
    con = sqlite3.connect(f"file:{IPDB}?mode=ro", uri=True)
    try:
        rows = con.execute(
            "SELECT name, ifnull(unit,''), price, period FROM info_price "
            "WHERE ifnull(usable,0)=1 AND price>0 GROUP BY name, unit").fetchall()
    finally:
        con.close()
    names = [r[0] for r in rows]
    idx = {}
    for nm, u, p, per in rows:
        idx.setdefault((nm, u), (p, per))
    return names, idx


UNIT_CONV = {("t", "kg"): 0.001, ("kg", "t"): 1000.0}


def _unit_ok(ip_unit: str, want_unit: str) -> tuple[bool, float]:
    """单位是否可用于比较；返回 (可用, 换算系数)。"""
    a = str(ip_unit or "").strip().lower().replace("m³", "m3").replace("m²", "m2")
    b = str(want_unit or "").strip().lower().replace("m³", "m3").replace("m²", "m2")
    if a and b and a == b:
        return True, 1.0
    f = UNIT_CONV.get((a, b))
    if f:
        return True, f
    return False, 0.0


def hint(name: str, unit: str, names, idx, threshold: float = 55.0,
         ref_base: float = 0.0) -> dict | None:
    from rapidfuzz import fuzz, process
    cands = []
    # 1) 人工别名优先
    for key, alts in ALIAS.items():
        if key in str(name):
            for a in alts:
                for (nm, u), (p, per) in idx.items():
                    ok, conv = _unit_ok(u, unit)
                    if a in nm and ok:
                        cands.append((100.0, nm, u or unit, float(p) * conv, per, "同义别名"))
    # 2) 模糊
    if not cands:
        hit = process.extractOne(str(name), names, scorer=fuzz.token_set_ratio)
        if hit and hit[1] >= threshold:
            nm = hit[0]
            for (n2, u2), (p, per) in idx.items():
                if n2 != nm:
                    continue
                ok, conv = _unit_ok(u2, unit)
                if ok:
                    cands.append((round(hit[1], 1), n2, u2 or unit, float(p) * conv, per, "名称模糊"))
                    break
    # 倍数守卫：参考价与定额基准价相差 3 倍以上一律不给（口径/规格必有一错）
    if ref_base:
        cands = [c for c in cands if 1 / 3 <= (c[3] / ref_base) <= 3]
    if not cands:
        return None
    cands.sort(key=lambda x: -x[0])
    sc, nm, u, p, per, how = cands[0]
    return {"参考价": round(float(p), 4), "来源材料": nm, "来源单位": u,
            "期次": per, "相似度": sc, "依据": how}


def build(pending_rows: list) -> list:
    names, idx = _ip_index()
    out = []
    for x in pending_rows:
        h = hint(x["材料"], x["单位"], names, idx, ref_base=x["定额基准价低"])
        out.append({"材料": x["材料"], "单位": x["单位"],
                    "涉及子目数": x["涉及子目数"],
                    "定额基准价": x["定额基准价低"],
                    "参考价": (h or {}).get("参考价"),
                    "参考来源": (h or {}).get("来源材料", ""),
                    "来源单位": (h or {}).get("来源单位", ""),
                    "期次": (h or {}).get("期次", ""),
                    "相似度": (h or {}).get("相似度"),
                    "依据": (h or {}).get("依据", "无合适参考"),
                    "建议": x.get("建议", "")})
    return out


def main() -> int:
    pm = importlib.util.spec_from_file_location("pm", os.path.join(HERE, "pending_materials.py"))
    mod = importlib.util.module_from_spec(pm)
    pm.loader.exec_module(mod)
    r = mod.collect(200)
    rows = build(r["明细"])
    got = sum(1 for x in rows if x["参考价"])
    print("待询价 %d 种｜有参考建议 %d 种（%.0f%%）"
          % (len(rows), got, 100.0 * got / max(len(rows), 1)))
    for x in rows[:12]:
        print("   %-20s %-5s 基准%8.2f 参考%9s  %-16s %s"
              % (str(x["材料"])[:18], x["单位"], x["定额基准价"],
                 x["参考价"], str(x["参考来源"])[:14], x["依据"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
