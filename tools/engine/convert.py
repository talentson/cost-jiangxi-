# -*- coding: utf-8 -*-
"""量价换算引擎：单位系数、配合比替换、厚度/运距调整。

规则（江西各年度一致，2024 同）：
  定额工程量 = 清单工程量 ÷ 单位系数
  基价（元/定额单位）× 定额工程量 = 合价
单位字符串形如 `m2`（系数1）、`100m2`（系数100）、`10m3`、`100延长米`。
"""
from __future__ import annotations

import re
import sqlite3
import os

ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out"))
DB = os.path.join(ROOT, "sjms_quota.sqlite")

FACTOR_RE = re.compile(r"^\s*(?:(\d+(?:\.\d+)?)\s*)?(.*)$")


def unit_factor(unit: str) -> tuple[float, str]:
    """把「100m2」「10m3」「m2」拆成 (系数, 基本单位)。"""
    u = str(unit or "").strip().replace("（", "(").replace("）", ")")
    m = FACTOR_RE.match(u)
    if not m:
        return 1.0, u
    fac = float(m.group(1)) if m.group(1) else 1.0
    base = (m.group(2) or "").strip()
    # 「100m2」里 m2 常写作 m2/m²/m³
    base = base.replace("㎡", "m2").replace("m²", "m2").replace("m³", "m3")
    return fac, base or u


def to_quota_qty(bill_qty: float, bill_unit: str, quota_unit: str) -> dict:
    """清单量 → 定额量。返回换算明细，便于在报表里写明依据。"""
    bf, bu = unit_factor(bill_unit)
    qf, qu = unit_factor(quota_unit)
    # 清单量先归一到基本单位
    base_qty = float(bill_qty or 0) * bf
    if bu and qu and bu != qu:
        # 单位不同（如清单 m2、定额 m3）→ 不可直换，交由调用方按厚度/规格换算
        return {"定额量": None, "说明": "单位不同(%s≠%s)，需按规格换算" % (bu, qu),
                "清单基本量": round(base_qty, 4), "定额系数": qf}
    qty = base_qty / qf if qf else 0.0
    return {"定额量": round(qty, 6), "说明": "%g%s ÷ %g = %g（定额单位 %s）"
            % (bill_qty, bill_unit or "", qf, qty, quota_unit or ""),
            "清单基本量": round(base_qty, 4), "定额系数": qf}


def quota_unit_of(code: str, book: str = "", db: str = DB) -> str:
    """查定额单位（优先消耗量表，其次老库 quota 表）。

    编号可带专业前缀（FJ17-1-1），需先剥离前缀再查。
    """
    import importlib.util as _iu
    import os as _os
    _here = _os.path.dirname(_os.path.abspath(__file__))
    prefix, raw = "", code
    try:
        sp = _iu.spec_from_file_location("qp", _os.path.join(_here, "quota_prefix.py"))
        qp = _iu.module_from_spec(sp)
        sp.loader.exec_module(qp)
        prefix, raw = qp.split(code)
        if prefix:
            info = qp.resolve(code, db=db)
            if info.get("状态") == "OK":
                book = info["册"]
                raw = info["编号"]
    except Exception:                                        # noqa: BLE001
        pass
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        sql = "SELECT 子目单位 FROM quota_consum_full WHERE 子目编号=?"
        args = [raw]
        if book:
            sql += " AND 册 LIKE ?"
            args.append("%" + book + "%")
        row = con.execute(sql + " LIMIT 1", args).fetchone()
        if row and row[0]:
            return row[0]
        row = con.execute("SELECT 单位 FROM quota WHERE 编号=? LIMIT 1", (raw,)).fetchone()
        return row[0] if row else ""
    finally:
        con.close()


def mixture_swap(item, from_kw: str, to_name: str, to_price: float):
    """配合比替换：把子目里名称含 from_kw 的材料换成 to_name（单价 to_price），数量不变。"""
    n = 0
    for c in item.consumptions:
        if c.kind == "材料" and from_kw in c.name:
            c.name = to_name
            c.price = float(to_price)
            n += 1
    return n


def thickness_adjust(base_item, per_unit_item, delta: float):
    """厚度/运距调整：base_item 为主子目，per_unit_item 为「每增减1单位」子目。"""
    extra = per_unit_item.total * float(delta or 0)
    return {"调整额": round(extra, 2),
            "说明": "%s × %g = %.2f" % (per_unit_item.code, delta, extra)}


def main() -> int:
    # 自检：A1-1 100m2、清单 500m2
    q = quota_unit_of("A1-1")
    r = to_quota_qty(500, "m2", q)
    print("A1-1 定额单位", q, "→", r)
    q2 = quota_unit_of("1-1-1", book="通用安装")
    print("1-1-1 定额单位", q2, "→", to_quota_qty(10, "台", q2))
    for u in ("m2", "100m2", "10m3", "100延长米", "100m2(投影)"):
        print("  %-12s → %s" % (u, unit_factor(u)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


# ---------------------------------------------------------------- 标号替换（配合比）

def _res_index(db: str = DB) -> dict:
    """从 gbq4_library.resources 建「名称(含等级)+单位 → 单价」索引。"""
    import os as _os
    lib = _os.path.join(ROOT, "gbq4_library.sqlite")
    out = {}
    if not _os.path.isfile(lib):
        return out
    con = sqlite3.connect(f"file:{lib}?mode=ro", uri=True)
    try:
        for name, unit, price in con.execute("SELECT name, ifnull(unit,''), price FROM resources"):
            if price:
                out[(name, unit)] = float(price)
    finally:
        con.close()
    return out


GRADE_RE = re.compile(r"(C\d{2,3}|M\d{1,2}(?:\.\d)?|砂浆\s*[A-Z]?\d(?:\.\d)?)")


def grade_swap(item, new_grade: str, db: str = DB) -> dict:
    """把子目里所有混凝土/砂浆材料的标号替换为 new_grade，单价按资源库重取。"""
    idx = _res_index(db)
    changed, missing = [], []
    for c in item.consumptions:
        if c.kind != "材料":
            continue
        m = GRADE_RE.search(c.name)
        if not m:
            continue
        old = m.group(1)
        if old == new_grade:
            continue
        new_name = c.name.replace(old, new_grade)
        new_price = idx.get((new_name, c.unit or "")) or idx.get((new_name, ""))
        if new_price is None:
            # 资源库无同名同单位项：尝试同名（忽略单位）模糊
            cand = [(k[0], v) for k, v in idx.items() if k[0] == new_name]
            new_price = cand[0][1] if cand else None
        if new_price is None:
            missing.append("%s→%s" % (c.name, new_name))
            continue
        changed.append({"材料": c.name, "原价": c.price, "新名": new_name, "新价": new_price})
        c.name = new_name
        c.price = float(new_price)
    return {"替换": changed, "缺失": missing}


def demo() -> int:
    import importlib.util
    here = os.path.dirname(os.path.abspath(__file__))
    spec = importlib.util.spec_from_file_location("q17", os.path.join(here, "quota2017_calc.py"))
    q17 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(q17)
    # 找一个含混凝土的子目
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    row = con.execute("SELECT 子目编号, 人材机名称 FROM quota_consum_full "
                      "WHERE 册 LIKE '%2017%' AND 人材机名称 LIKE '%C2%' LIMIT 1").fetchone()
    con.close()
    if not row:
        print("未找到含混凝土子目")
        return 0
    code, mname = row
    item = q17.load_norm(code, book="2017")
    b0 = item.cost()["定额基价"]
    r = grade_swap(item, "C30")
    b1 = item.cost()["定额基价"]
    print("子目 %s 含 %s" % (code, mname))
    print("  原基价 %.2f → 换 C30 后 %.2f（%+.2f）" % (b0, b1, b1 - b0))
    for x in r["替换"][:4]:
        print("    %s %.2f → %s %.2f" % (x["材料"], x["原价"], x["新名"], x["新价"]))
    if r["缺失"]:
        print("    缺失 %d 项" % len(r["缺失"]))
    return 0
