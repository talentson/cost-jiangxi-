# -*- coding: utf-8 -*-
"""材料价差表：区分「定额基准价」与「信息价」，按子目/工程汇总价差。

造价口径（江西各版一致）：
    某材料价差 = （信息价 − 定额基准价）× 该材料用量
    价差只计取税金，不计管理费/利润/规费。

关键区分：
  · 纯人工子目（无材料）→ 不参与材料价差；
  · 有材料但信息价缺失 → 标「待询价」，**不按 0 处理**，不计入价差合计；
  · 单位不一致 → 不强行换算，标「单位不符」跳过。
"""
from __future__ import annotations

import os
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(HERE)), "out"))
DB = os.path.join(ROOT, "sjms_quota.sqlite")
OUT_XLSX = os.path.join(ROOT, "造价资料采集-江西", "00_清单", "材料价差调整表.xlsx")


def _ip():
    import importlib.util
    sp = importlib.util.spec_from_file_location("ip", os.path.join(HERE, "info_price.py"))
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


_IDX_CACHE = None


def _fuzzy_index():
    """信息价名称索引（进程内缓存一次，避免每次 build_diff 重建）。"""
    global _IDX_CACHE
    if _IDX_CACHE is not None:
        return _IDX_CACHE
    sys.path.insert(0, r"D:/dsh/计价软件/_pylibs2")
    from rapidfuzz import fuzz, process
    import importlib.util as _iu
    _sp = _iu.spec_from_file_location("ipc", os.path.join(HERE, "ip_cache.py"))
    ipc = _iu.module_from_spec(_sp)
    _sp.loader.exec_module(ipc)
    data = ipc.load()
    if not data:
        return None, None, None
    names, idx, buckets = [], {}, {}
    for nm, recs in data.items():
        names.append(nm)
        buckets.setdefault(str(nm)[:1], []).append(nm)   # 首字分桶，缩小模糊搜索范围
        for u, p, per, _tx in recs:
            idx.setdefault((nm, u), (p, per))
            idx.setdefault((nm, u.upper()),
                           (p, per))     # 大小写兼容（信息价有 "T"/"t" 混用）
    _IDX_CACHE = ({"names": names, "idx": idx, "buckets": buckets}, None, (fuzz, process))
    return _IDX_CACHE


import re as _re

# 名称归一化：去掉规格、材质前缀，保留主词
_STRIP = ('热轧', '冷轧', '镀锌', '不锈钢', '普通', '优质', '综合', '中', '簿', '薄')


def _core(name: str) -> str:
    t = _re.sub(r"[（(][^）)]{0,24}[)）]", "", str(name or ""))
    t = _re.sub(r"[A-Za-zα-ωΑ-Ω]*[\d]+[\d.\-~～]*(?:mm|cm|m|kg|t|kW|#)?", "", t)
    t = _re.sub(r"[\s　].*$", "", t)
    return t.strip() or str(name or "")


# 单价换算：元/t → 元/kg 要除以 1000（1t = 1000kg）
UNIT_CONV = {("t", "kg"): 0.001, ("kg", "t"): 1000.0}

# 体积↔质量换算（密度 t/m3）：仅对已知类别启用，避免臆造
DENSITY = {
    "砂浆": 1.75, "混凝土": 2.40, "砼": 2.40, "水": 1.0,
    "水泥": 1.30, "石灰": 1.20, "砂": 1.45, "碎石": 1.48, "土": 1.80,
}


def _density_conv(qty_price: float, from_u: str, to_u: str, name: str) -> float | None:
    """按密度把 元/m3 换成 元/t（或反向）。"""
    fu, tu = _norm_unit(from_u), _norm_unit(to_u)
    if {fu, tu} != {"m3", "t"}:
        return None
    d = next((v for k, v in DENSITY.items() if k in str(name or "")), None)
    if not d:
        return None
    return qty_price / d if fu == "m3" else qty_price * d

# 单位别名归一到规范写法（m³/m3、kW·h/度、m²/m2 等）
UNIT_ALIAS = {
    "m³": "m3", "m3": "m3", "立方米": "m3", "方": "m3",
    "m²": "m2", "m2": "m2", "平方米": "m2",
    "kw·h": "kwh", "kw.h": "kwh", "kwh": "kwh", "度": "kwh",
    "t": "t", "吨": "t", "kg": "kg", "千克": "kg", "公斤": "kg",
    "台班": "台班", "个": "个", "套": "套", "只": "只", "m": "m", "米": "m",
}


UNIT_LIKE = ("m", "m2", "m3", "m²", "m³", "kg", "t", "个", "只", "套", "台", "根", "块",
             "张", "副", "组", "樘", "处", "座", "元", "工日", "台班", "kW·h", "kwh")


def _clean_unit(u: str, name: str = "") -> str:
    """单位字段被误填规格（如钢筋单位写「Φ10以内」）时，按材料类别推断真实单位。"""
    t = str(u or "").strip()
    low = t.lower().replace("m³", "m3").replace("m²", "m2")
    if low in [x.lower() for x in UNIT_LIKE] or low.replace("·", "") in ("kwh",):
        return t
    n = str(name or "")
    if any(k in n for k in ("钢筋", "型钢", "角钢", "钢板", "钢轨", "螺栓", "焊条", "铁丝")):
        return "kg" if "焊条" in n or "螺栓" in n or "铁丝" in n else "t"
    if any(k in n for k in ("混凝土", "砂浆", "水", "油", "气")) and "m" not in low:
        return "m3"
    if any(k in n for k in ("模板", "薄膜", "布", "纸")) and "m" not in low:
        return "m2"
    return t


def _norm_unit(u: str) -> str:
    t = str(u or "").strip().lower().replace(" ", "")
    return UNIT_ALIAS.get(t, t)


# 地区：默认景德镇（本地项目），可覆盖
DEFAULT_CITY = os.environ.get("PRICING_CITY", "景德镇")
CONCRETE_KW = ("混凝土", "砼")
GRADE_RE = _re.compile(r"(C\d{2,3})")


def _concrete_match(name: str, unit: str, city: str) -> dict | None:
    """混凝土专项匹配：按「砼/非泵送砼 + 规格含 Cxx + 地区」取信息价。

    信息价里混凝土记作「非泵送砼 / 泵送砼」，规格在 spec 字段（如「C20普通碎石砼」），
    名称里并不含「商品混凝土」字样——这是此前匹配不到的原因。
    """
    if not any(k in (name or "") for k in CONCRETE_KW):
        return None
    g = GRADE_RE.search(name or "") or GRADE_RE.search(unit or "")
    if not g:
        return None
    grade = g.group(1)
    ip = _ip()
    if not os.path.isfile(ip.DB):
        return None
    con = sqlite3.connect(f"file:{ip.DB}?mode=ro", uri=True)
    try:
        rows = con.execute(
            "SELECT name, spec, unit, price, period, ifnull(tax,'') FROM info_price "
            "WHERE ifnull(usable,0)=1 AND price>0 AND (name LIKE '%砼%' OR name LIKE '%混凝土%') "
            "AND ifnull(spec,'') LIKE ? AND city LIKE ? "
            "ORDER BY period DESC LIMIT 5", ("%" + grade + "%", "%" + city + "%")).fetchall()
        if not rows:
            rows = con.execute(
                "SELECT name, spec, unit, price, period FROM info_price "
                "WHERE ifnull(usable,0)=1 AND price>0 AND (name LIKE '%砼%' OR name LIKE '%混凝土%') "
                "AND ifnull(spec,'') LIKE ? ORDER BY period DESC LIMIT 5",
                ("%" + grade + "%",)).fetchall()
    finally:
        con.close()
    for nm, spec, u, price, period, tx in rows:
        iu, cu = _norm_unit(u), _norm_unit(unit)
        if iu and cu and iu != cu:
            continue
        return {"price": float(price), "period": period, "unit": u, "tax": tx,
                "matched_name": "%s %s" % (nm, spec), "by": "混凝土专项(%s)" % city}
    return None


BASIC = ("水", "电", "汽油", "柴油", "风", "蒸汽", "煤", "木柴")


def _basic_match(name: str, unit: str, city: str) -> dict | None:
    """基础材料（水/电/油/气）：名称与单位都必须精确，且优先本地区价格。"""
    ip = _ip()
    if not os.path.isfile(ip.DB):
        return None
    cu = _norm_unit(unit)
    con = sqlite3.connect(f"file:{ip.DB}?mode=ro", uri=True)
    try:
        for scope in ("%" + city + "%", "%"):
            rows = con.execute(
                "SELECT unit, price, period, ifnull(tax,'') FROM info_price "
                "WHERE ifnull(usable,0)=1 AND price>0 AND name=? AND city LIKE ? "
                "ORDER BY period DESC LIMIT 20", (name, scope)).fetchall()
            for u, price, period, tx in rows:
                if _norm_unit(u) == cu:
                    return {"price": float(price), "period": period, "unit": u, "tax": tx,
                            "matched_name": name, "by": "基础材料"}
    finally:
        con.close()
    return None


def _unit_of(nm: str, idx: dict) -> str:
    for (n2, u), _v in idx.items():
        if n2 == nm:
            return u
    return ""


def _price_of(nm: str, idx: dict):
    for (n2, _u), v in idx.items():
        if n2 == nm:
            return v[0]
    return None


def _period_of(nm: str, idx: dict) -> str:
    for (n2, _u), v in idx.items():
        if n2 == nm:
            return v[1]
    return ""


def _ratio_ok(price: float, ref_base: float) -> bool:
    """倍数守卫：与定额基准价相差 3 倍以上视为口径不同，不予采用。"""
    if not ref_base:
        return True
    return 1 / 3 <= (price / ref_base) <= 3


def _unit_ok(ip_unit: str, want_unit: str) -> tuple[bool, float]:
    """单位可比性：一致或 t↔kg 可换算。"""
    a = _norm_unit(ip_unit)
    b = _norm_unit(want_unit)
    if a and b and a == b:
        return True, 1.0
    f = UNIT_CONV.get((a, b))
    if f:
        return True, f
    return False, 0.0


def _match(name: str, unit: str, ip, fz, threshold: float = 72.0, ref_base: float = 0.0):
    """先精确（含单位），再按主词模糊（阈值 72），并在单位可换算时换算。"""
    hit = ip.latest(name, unit=unit or "")
    if hit and hit.get("price"):
        return hit, "精确"
    if not fz:
        return None, ""
    pack, _none, (fuzz, process) = fz
    names, idx, buckets = pack["names"], pack["idx"], pack["buckets"]
    # ① 主词包含（C 类）：主词长度≥2 且为某信息价名称的子串或被包含
    core = _core(name)
    if len(core) >= 2:
        for nm in names:
            c2 = _core(nm)
            if not c2 or len(c2) < 2:
                continue
            if core == c2 or (core in c2 and len(core) >= len(c2) * 0.6):
                ok, conv = _unit_ok(_unit_of(nm, idx), unit)
                if ok:
                    pr = _price_of(nm, idx)
                    if pr is None:
                        continue
                    cand = {"price": pr * conv, "period": _period_of(nm, idx),
                            "unit": unit, "matched_name": nm, "by": "主词包含"}
                    if _ratio_ok(cand["price"], ref_base):
                        return cand, "主词包含"
    # ② 模糊
    pool = names
    cand = process.extractOne(core, [_core(n) for n in pool], scorer=fuzz.token_set_ratio)
    if not cand or cand[1] < threshold:
        return None, ""
    nm = pool[cand[2]] if isinstance(cand[2], int) else cand[0]
    # 优先同单位，其次可换算单位
    v = idx.get((nm, unit or ""))
    used_unit = unit or ""
    if v is None:
        for (n2, u2), x in idx.items():
            if n2 != nm:
                continue
            conv = UNIT_CONV.get((u2, unit or ""))
            if conv:
                v = (x[0] * conv, x[1])
                used_unit = unit
                break
            if u2 == "" or not unit:
                v = x
                used_unit = u2
                break
    if v is None:
        return None, ""
    return {"price": v[0], "period": v[1], "unit": used_unit, "matched_name": nm,
            "score": cand[1]}, "模糊%.0f" % cand[1]


def _resolve(code: str, book: str, db: str) -> tuple[str, str]:
    """剥离专业前缀，返回 (原编号, 册名)；带前缀时册名精确。"""
    import importlib.util as _iu
    try:
        sp = _iu.spec_from_file_location("qp", os.path.join(HERE, "quota_prefix.py"))
        qp = _iu.module_from_spec(sp)
        sp.loader.exec_module(qp)
        prefix, raw = qp.split(code)
        if prefix:
            info = qp.resolve(code, db=db)
            if info.get("状态") == "OK":
                return info["编号"], info["册"]
        return raw, book
    except Exception:                                        # noqa: BLE001
        return code, book


def composition(code: str, book: str = "2017", db: str = DB) -> dict:
    """判断子目构成：纯人工 / 含材料 / 含机械 等。"""
    code, book = _resolve(code, book, db)
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        rows = con.execute(
            "SELECT DISTINCT 类别 FROM quota_consum_full WHERE 子目编号=? "
            "AND 册 LIKE ?", (code, "%" + book + "%")).fetchall()
    finally:
        con.close()
    kinds = {str(r[0]) for r in rows}
    label = ("人工" if "1" in kinds else "") + ("材料" if "2" in kinds else "") \
            + ("机械" if "3" in kinds else "")
    return {"构成": label or "空", "有人工": "1" in kinds, "有材料": "2" in kinds,
            "有机械": "3" in kinds, "可做材料价差": "2" in kinds}


def build_diff(codes: list, qty_map: dict | None = None, book: str = "2017",
               db: str = DB, quota_price_basis: str = "除税",
               period: str = "") -> dict:
    """对若干子目生成材料价差明细。

    codes: 子目编号列表；qty_map: {编号: 定额工程量}（缺省 1）
    """
    ip = _ip()
    fz = _fuzzy_index()
    # 综合税率表（赣建价〔2019〕1号 / 〔2018〕1号），按期间自动选
    import importlib.util as _iu
    _sp = _iu.spec_from_file_location("mt", os.path.join(HERE, "material_tax.py"))
    mt = _iu.module_from_spec(_sp)
    _sp.loader.exec_module(mt)
    rates_tbl = mt.rates_of(period)
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    rows_all = []
    skipped_no_mat, skipped_pending, unit_bad = [], [], []
    for _code0 in codes:
        code, b2 = _resolve(_code0, book, db)
        comp = composition(_code0, book=book, db=db)
        if not comp["可做材料价差"]:
            skipped_no_mat.append({"编号": code, "构成": comp["构成"],
                                   "原因": "无材料，不参与材料价差"})
            continue
        q = float((qty_map or {}).get(_code0) or (qty_map or {}).get(code) or 1.0)
        rows = con.execute(
            "SELECT 人材机名称, 人材机单位, 单价, 消耗量 FROM quota_consum_full "
            "WHERE 子目编号=? AND 册 LIKE ? AND 类别='2'",
            (code, "%" + b2 + "%")).fetchall()
        # 同编号多册只取一册
        seen = set()
        for name, unit, base_price, use in rows:
            key = (name, unit, base_price)
            if key in seen:
                continue
            seen.add(key)
            usage = float(use or 0) * q
            # 人工补价优先
            hit = None
            try:
                _sp2 = _iu.spec_from_file_location("mp", os.path.join(HERE, "manual_price.py"))
                mp = _iu.module_from_spec(_sp2)
                _sp2.loader.exec_module(mp)
                hit = mp.lookup(name, unit or "", db=db)
            except Exception:                                # noqa: BLE001
                hit = None
            if hit:
                how = "人工补价"
            hit = hit or _concrete_match(name, unit or "", DEFAULT_CITY)
            how = "混凝土专项" if hit else ""
            if not hit:
                # 基础材料（水/电/气/油）必须精确同名同单位，禁止模糊
                if str(name).strip() in ("水", "电", "汽油", "柴油", "风", "蒸汽"):
                    hit = _basic_match(name, unit or "", DEFAULT_CITY)
                    how = "基础材料(地区)" if hit else ""
                else:
                    hit, how = _match(name, unit or "", ip, fz, ref_base=float(base_price or 0))
            unit = _clean_unit(unit, name)
            rec = {"子目编号": _code0, "材料": name, "单位": unit,
                   "定额基准价": round(float(base_price or 0), 4),
                   "用量": round(usage, 4), "信息价": None, "价差单价": None,
                   "价差金额": None, "期数": "", "状态": ""}
            if not (hit and hit.get("price")):
                rec["状态"] = "待询价"
                skipped_pending.append(rec)
                rows_all.append(rec)
                continue
            iu = _norm_unit(hit.get("unit") or "")
            cu = _norm_unit(unit or "")
            if iu and cu and iu != cu:
                conv = _density_conv(float(hit["price"]), iu, cu, name)
                if conv is not None:
                    hit = dict(hit)
                    hit["price"] = conv
                    hit["unit"] = cu
                    hit["_density"] = True
                    iu = cu
                rec["状态"] = "单位不符(%s≠%s)" % (cu, iu)
                rec["信息价"] = round(float(hit["price"]), 4)
                unit_bad.append(rec)
                rows_all.append(rec)
                continue
            # 口径统一：定额价为「除税」时，信息价（含税）需换算成除税再比
            ip_incl = float(hit["price"])
            tax_field = hit.get("tax") or ""
            cat = "商品混凝土" if ("混凝土" in name or "砼" in name) else (
                "砂土石" if any(k in name for k in ("砂", "碎石", "石屑", "土", "粘土")) else "一般材料")
            # 用「平均税率（综合扣税率）」而非名义税率：
            #   商品混凝土 2024 起按一般计税 → 12.75%；此前简易 → 3.01%（赣建价〔2019〕1号）
            if cat == "商品混凝土":
                rate = mt.concrete_rate(period or "2026-09")[0]
            else:
                rate = rates_tbl.get(cat, rates_tbl["一般材料"])
            if str(quota_price_basis) == "除税":
                ex = mt.ex_tax(ip_incl, rate)
                ip_price = ex
                rec["信息价(含税)"] = round(ip_incl, 4)
                rec["税率"] = rate
            else:
                ip_price = ip_incl
                rec["信息价(含税)"] = round(ip_incl, 4)
                rec["税率"] = rate
            base_p = rec["定额基准价"]
            # 倍数守卫：信息价与定额基准价相差 3 倍以上，判口径异常不计价差
            if base_p > 0 and (ip_price / base_p > 3 or ip_price / base_p < 1 / 3):
                rec.update({"信息价": round(ip_price, 4), "状态": "倍数异常(%.1f×)，需人工核"
                            % (ip_price / base_p)})
                unit_bad.append(rec)
                rows_all.append(rec)
                continue
            d = round(ip_price - base_p, 4)
            rec["换算说明"] = ("按密度换算" if hit.get("_density") else "")
            rec.update({"信息价": round(ip_price, 4), "价差单价": d,
                        "价差金额": round(d * usage, 2), "期数": hit.get("period", ""),
                        "状态": ("已调整" if abs(d) > 1e-9 else "无价差")
                                 + ("·" + str(hit.get("matched_name") or how)[:18] if how and how != "精确" else "")})
            rows_all.append(rec)
    con.close()
    total = round(sum(r["价差金额"] for r in rows_all if r["价差金额"] is not None), 2)
    return {"明细": rows_all, "价差合计": total,
            "可调整行": sum(1 for r in rows_all if r["价差金额"] is not None),
            "待询价行": len(skipped_pending), "单位不符行": len(unit_bad),
            "无材料子目": skipped_no_mat}


def export(result: dict, path: str = OUT_XLSX) -> str:
    from openpyxl import Workbook
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    from tools.engine.cost_collect import _sheet
    wb = Workbook()
    wb.remove(wb.active)
    cols = ["子目编号", "材料", "单位", "定额基准价", "信息价", "价差单价", "用量",
            "价差金额", "期数", "状态", "信息价(含税)", "税率"]
    _sheet(wb, "价差明细", result["明细"], cols)
    _sheet(wb, "待询价", [r for r in result["明细"] if r["状态"] == "待询价"], cols)
    _sheet(wb, "单位不符", [r for r in result["明细"] if str(r["状态"]).startswith("单位不符")], cols)
    _sheet(wb, "倍数异常", [r for r in result["明细"] if str(r["状态"]).startswith("倍数异常")], cols)
    _sheet(wb, "无材料子目", result["无材料子目"], ["编号", "构成", "原因"])
    os.makedirs(os.path.dirname(path), exist_ok=True)
    wb.save(path)
    return path


def main() -> int:
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    codes = [r[0] for r in con.execute(
        "SELECT DISTINCT 子目编号 FROM quota_consum_full WHERE 册 LIKE '%2017%' "
        "AND 类别='2' LIMIT 60")]
    pure_labor = [r[0] for r in con.execute(
        "SELECT 子目编号 FROM quota_consum_full WHERE 册 LIKE '%2017%' GROUP BY 子目编号 "
        "HAVING SUM(CASE WHEN 类别='2' THEN 1 ELSE 0 END)=0 LIMIT 5")]
    con.close()
    basis = os.environ.get("PRICING_DIFF_BASIS", "除税")
    r = build_diff(codes + pure_labor, quota_price_basis=basis)
    p = export(r)
    print("价差明细 %d 行（%s口径）｜价差合计 %s｜待询价 %d｜单位不符 %d｜无材料子目 %d"
          % (len(r["明细"]), basis, format(r["价差合计"], ",.2f"), r["待询价行"],
             r["单位不符行"], len(r["无材料子目"])))
    for x in r["明细"][:5]:
        print("   %-10s %-16s 基准%8.2f 信息价%8s 价差%9s %s"
              % (x["子目编号"], str(x["材料"])[:14], x["定额基准价"],
                 x["信息价"], x["价差金额"], x["状态"]))
    print("   → %s" % p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
