# -*- coding: utf-8 -*-
"""表-07 人工材料机械汇总：按「定额编号 + 定额量」从消耗量库汇总人材机。

本模块只管**算数**，不管出件（出件在 ``cost_report._std_table07_rows``）。
把查询与排版分开，是因为这张表的每一分钱都要能被追到库里某一行 —— 排版代码越短，
越不容易在中间悄悄改数。

口径（一条也不许自行发挥）::

    某个子目某条人材机：贡献数量 = 定额量 × 消耗量；贡献金额 = 贡献数量 × 单价
    汇总（按 类别 + 名称 + 单位）：数量 = Σ贡献数量；合价 = Σ贡献金额
    单价 = 消耗量库 quota_consum_full.单价（原样取，不由本模块反算）

三条必须显式处理的边界：

1. **跨册同号**（真实库 12,372 个编号跨多册）：同一编号在房建 2017 与市政 2017 都有、
   基价不同。本模块按「清单明细里的基价」反查该用哪一册 —— 清单明细的基价是
   组价时真正用的那一册算出来的，本表只有锁定同一册，总计才与分部分项对得上。
   两册相加是最典型的静默出错（``3-3-23`` 曾因此 5,119.65 vs 正确 3,607.18）。
2. **未计价主材（类别 4/5）**：真实库里 17,980 行、单价是占位值 12.75，
   **不在定额基价里**（实测：基价 = Σ类别1/2/3，不含 4/5）。混进本表就是把假钱
   加进人材机合计，所以一律排除并计数披露。
3. **人工补价**：``material_price_manual`` 有该材料时，本表按补价出数并标
   ``copied_from_source``。补价存的是含税价，按 ``material_tax.pick_price`` 的
   既有口径换成除税价（一般计税）或原样用含税价（简易计税）—— 不另立一套换算。
"""
from __future__ import annotations

import importlib.util
import os
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(HERE)), "out"))
DB = os.path.join(ROOT, "sjms_quota.sqlite")

#: 类别代码 → 段名（真实库只有 1/2/3 计入基价）
CATEGORIES = {"1": "人工", "2": "材料", "3": "机械"}
#: 段顺序（表-07 的排版顺序）
CATEGORY_ORDER = ("人工", "材料", "机械")
#: 不进基价、也不进本表的类别（未计价主材 / 设备，单价为占位值）
UNPRICED = ("4", "5")

#: 一次 SQL 的编号个数上限（SQLite 变量数上限 999，留余量）
_CHUNK = 400


def _load_material_tax():
    """按包内 / tools.engine / 单文件三种方式加载 material_tax（含税除税的唯一事实源）。"""
    try:
        from . import material_tax as m                  # tools.engine.resource_summary
        return m
    except ImportError:
        pass
    try:
        from tools.engine import material_tax as m
        return m
    except ImportError:
        pass
    spec = importlib.util.spec_from_file_location(
        "_rs_material_tax", os.path.join(HERE, "material_tax.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


_TAX = _load_material_tax()


def _load_quota_prefix():
    """加载 quota_prefix（专业前缀的唯一事实源）：``FJ17-5-17`` → (``FJ17``, ``5-17``)。

    带前缀的编号是**唯一能证明该用哪一册**的信息（``FJ17`` = 房建 2017，
    ``SZ17`` = 市政 2017）。前缀只出现在清单明细里、不出现在消耗量库的
    子目编号上，所以查库前必须拆掉，查回来再按前缀过滤候选册。
    """
    try:
        from . import quota_prefix as m
        return m
    except ImportError:
        pass
    try:
        from tools.engine import quota_prefix as m
        return m
    except ImportError:
        pass
    spec = importlib.util.spec_from_file_location(
        "_rs_quota_prefix", os.path.join(HERE, "quota_prefix.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


_QP = _load_quota_prefix()


def split_code(code: str) -> tuple[str, str]:
    """``FJ17-5-17`` → (``FJ17``, ``5-17``)；无前缀 → (``""``, 原编号)。"""
    try:
        prefix, raw = _QP.split(code)
    except Exception:                                     # noqa: BLE001
        return "", str(code or "")
    return prefix, str(raw or "")


def book_matches_prefix(book: str, prefix: str) -> bool:
    """该册的专业前缀是否等于给定前缀（``FJ17`` 只匹配房建 2017）。"""
    if not prefix:
        return True
    try:
        return _QP.book_prefix(book) == prefix
    except Exception:                                     # noqa: BLE001
        return False


def default_db() -> str:
    return DB


# ---------------------------------------------------------------------------
# 1) 清单明细 → 待汇总条目
# ---------------------------------------------------------------------------

def entries(bills) -> list[dict]:
    """从 ``result["清单明细"]`` 抽「定额编号 + 定额量 + 基价」。

    没有定额编号的行**不猜**（多专业汇总结果只有金额）—— 它们由调用方判定为
    「无清单明细，无法汇总」。这里只如实返回能汇总的那部分。
    """
    out = []
    for x in bills or []:
        if not isinstance(x, dict):
            continue
        status = x.get("状态")
        if status not in (None, "", "OK"):
            continue                                  # 组价失败的行没有定额量可言
        code = str(x.get("定额编号") or "").strip()
        if not code:
            continue
        qty = x.get("定额量")
        if qty is None:
            continue
        try:
            qty = float(qty)
        except (TypeError, ValueError):
            continue
        base = x.get("基价")
        out.append({
            "定额编号": code,
            "定额量": qty,
            "基价": None if base is None else float(base),
            "清单": x.get("清单") or x.get("清单名称") or x.get("名称") or "",
            "人工费": None if x.get("人工费") is None else float(x["人工费"]),
            "材料费": None if x.get("材料费") is None else float(x["材料费"]),
            "机械费": None if x.get("机械费") is None else float(x["机械费"]),
        })
    return out


# ---------------------------------------------------------------------------
# 2) 库里取消耗量（按册分组，供锁册用）
# ---------------------------------------------------------------------------

def _fetch(con, codes) -> dict:
    """返回 {(册, 子目编号): [行…]}；行 = (基价, 人材机编号, 名称, 单位, 单价, 消耗量, 类别)。"""
    rows: dict = {}
    codes = list(codes)
    for i in range(0, len(codes), _CHUNK):
        part = codes[i:i + _CHUNK]
        marks = ",".join("?" * len(part))
        sql = ("SELECT 册, 子目编号, 基价, 人材机编号, 人材机名称, 人材机单位, "
               "单价, 消耗量, 类别 FROM quota_consum_full "
               "WHERE 子目编号 IN (%s) ORDER BY 册, CAST(类别 AS INTEGER)" % marks)
        for r in con.execute(sql, part):
            rows.setdefault((r[0], r[1]), []).append(r[2:])
    return rows


def _base_of(rows) -> float:
    """该子目在定额基价口径下的人材机合计（只算类别 1/2/3）。"""
    total = 0.0
    for _base, _no, _name, _unit, price, qty, kind in rows:
        if str(kind) not in CATEGORIES:
            continue
        total += float(price or 0) * float(qty or 0)
    return round(total, 2)


def pick_book(cands: dict, hint=None):
    """在多册候选中锁定一册。返回 ``(册, 行, 依据)``。

    ``cands`` = {册: 行列表}。优先级：

    1. 只有一册 → 就是它；
    2. 给了清单明细的基价 → 取「人材机合计最接近该基价」的一册（容差 0.05，
       定额基价与逐行相乘之间只可能有舍入差）；命中即 ``依据="按清单基价锁册"``；
    3. 都对不上 → 优先含 ``2017`` 的册（本项目主力定额），再按册名排序，
       依据写 ``"基价不符，退回优先册"``（调用方据此在表脚披露）。
    """
    if not cands:
        return None, [], "无候选"
    if len(cands) == 1:
        book, rows = next(iter(cands.items()))
        return book, rows, "唯一册"
    scored = sorted(((abs(_base_of(rows) - float(hint)), book, rows)
                     for book, rows in cands.items()), key=lambda x: (x[0], x[1]))
    if hint is not None and scored[0][0] <= 0.05:
        return scored[0][1], scored[0][2], "按清单基价锁册"
    prefer = [x for x in scored if "2017" in x[1]]
    pick = (prefer or scored)[0]
    return pick[1], pick[2], "基价不符，退回优先册"


# ---------------------------------------------------------------------------
# 3) 人工补价
# ---------------------------------------------------------------------------

def manual_prices(db: str) -> dict:
    """{(材料, 单位): {含税价, 税率, 来源, 询价日期}}；表不存在/为空时返回 {}。"""
    if not db or not os.path.isfile(db):
        return {}
    con = sqlite3.connect("file:%s?mode=ro" % db, uri=True)
    try:
        rows = con.execute(
            "SELECT 材料, 单位, 含税价, 税率, 来源, 询价日期 FROM material_price_manual"
        ).fetchall()
    except sqlite3.OperationalError:
        rows = []
    finally:
        con.close()
    out = {}
    for name, unit, incl, tax, src, day in rows:
        out[(str(name or ""), str(unit or ""))] = {
            "含税价": float(incl or 0), "税率": float(tax or 0),
            "来源": str(src or ""), "询价日期": str(day or ""),
        }
    return out


# ---------------------------------------------------------------------------
# 4) 汇总
# ---------------------------------------------------------------------------

def summarize(bills, *, db: str | None = None, tax_mode: str = "一般计税") -> dict:
    """汇总人材机。``bills`` 直接给 ``result["清单明细"]``。

    返回::

        {"items": [...],      # 每个 (类别,名称,单位) 一行，段内已按合价降序
         "groups": {...},     # 段小计 {段名: {"数量","合价","行数"}}
         "total": float,      # 全表合价
         "trace": [...],      # 每一笔贡献（子目级），供人工核对与审计
         "stats": {...}}      # 锁册、未计价、未命中、基价差异、补价影响
    """
    db = db or DB
    items_in = entries(bills)
    stats = {
        "库": db, "库存在": os.path.isfile(db),
        "子目数": len(items_in), "命中子目数": 0,
        "未命中": [], "锁册": {}, "锁册依据": {}, "多册同名": [],
        "未计价行数": 0, "未计价子目数": 0,
        "基价差异": [], "换算子目": [], "补价行": [], "补价影响": 0.0,
        "直接费": 0.0, "跳过条目": 0,
    }
    trace: list[dict] = []
    if not items_in or not stats["库存在"]:
        return {"items": [], "groups": {}, "total": 0.0, "trace": trace, "stats": stats}

    manual = manual_prices(db)
    con = sqlite3.connect("file:%s?mode=ro" % db, uri=True)
    try:
        raw = _fetch(con, {split_code(e["定额编号"])[1] for e in items_in})
    finally:
        con.close()

    # 按原编号归并候选册（前缀在下面按专业过滤）
    by_code: dict = {}
    for (book, code), rows in raw.items():
        by_code.setdefault(code, {})[book] = rows

    agg: dict = {}
    unpriced_units: set = set()
    for e in items_in:
        code = e["定额编号"]
        prefix, raw_code = split_code(code)
        cands = by_code.get(raw_code)
        if prefix and cands:
            # 前缀指定了专业与年份：只留该专业那一册。这是 3-3-23 这类重号
            # 唯一靠得住的判据（比基价反查更硬），所以先按前缀筛，再交给 pick_book。
            narrowed = {b: r for b, r in cands.items() if book_matches_prefix(b, prefix)}
            if narrowed:
                cands = narrowed
        if not cands:
            stats["未命中"].append(code)
            continue
        if len(cands) > 1:
            if code not in stats["多册同名"]:
                stats["多册同名"].append(code)
        book, rows, why = pick_book(cands, e["基价"])
        if not rows:
            stats["未命中"].append(code)
            continue
        stats["命中子目数"] += 1
        stats["锁册"][code] = book
        stats["锁册依据"][code] = why
        base = _base_of(rows)
        # 直接费口径取清单明细的基价（组价时真正用的那个数），缺了才退回库算基价 ——
        # 这样「本表合计 vs 直接费」的差额只会来自补价替换与逐笔舍入，不会被两套基价搅进来
        stats["直接费"] += (e["基价"] if e["基价"] is not None else base) * e["定额量"]
        if e["基价"] is not None and abs(base - e["基价"]) > 0.05:
            stats["基价差异"].append({"定额编号": code, "册": book,
                                     "库算基价": base, "清单基价": e["基价"]})
        # 组价时做过换算/换价的话，清单明细的三费与库里的原始值会对不上 —— 记下来披露
        three = {"人工": 0.0, "材料": 0.0, "机械": 0.0}
        for r in rows:
            cat = CATEGORIES.get(str(r[6]))
            if cat:
                three[cat] += float(r[4] or 0) * float(r[5] or 0)
        gap = 0.0
        for cat, key in (("人工", "人工费"), ("材料", "材料费"), ("机械", "机械费")):
            if e.get(key) is None:
                continue
            gap = max(gap, abs(round(three[cat], 2) - e[key]))
        if gap > 0.02:
            stats["换算子目"].append({"定额编号": code, "差": round(gap, 2)})

        for _base_p, no, name, unit, price, qty, kind in rows:
            kind = str(kind)
            if kind in UNPRICED:
                stats["未计价行数"] += 1
                unpriced_units.add((code, book))
                continue
            cat = CATEGORIES.get(kind)
            if not cat:
                stats["跳过条目"] += 1
                continue
            name = str(name or "")
            unit = str(unit or "")
            n = e["定额量"] * float(qty or 0)
            p = float(price or 0)
            source = "computed"
            note = ""
            if cat == "材料":
                mp = manual.get((name, unit))
                if mp:
                    chosen = _TAX.pick_price(mp["含税价"], mp["税率"], tax_mode)
                    p = float(chosen["采用单价"])
                    source = "copied_from_source"
                    note = ("单价来自人工补价（含税 %s ÷ (1+%g%%) = %s，%s；来源：%s%s）"
                            % (format(mp["含税价"], ".2f"), mp["税率"],
                               format(p, ".2f"), chosen["采用"],
                               mp["来源"] or "未填",
                               "，询价日期 %s" % mp["询价日期"] if mp["询价日期"] else ""))
                    stats["补价影响"] += (p - float(price or 0)) * n
                    if name not in stats["补价行"]:
                        stats["补价行"].append(name)
            trace.append({"定额编号": code, "清单": e["清单"], "册": book,
                          "定额量": e["定额量"], "类别": cat, "名称": name,
                          "单位": unit, "消耗量": float(qty or 0), "单价": p,
                          "数量": round(n, 6), "金额": round(n * p, 2),
                          "单价来源": source, "备注": note,
                          "人材机编号": str(no or "")})
            key = (cat, name, unit)
            slot = agg.setdefault(key, {"类别": cat, "名称": name, "单位": unit,
                                        "数量": 0.0, "合价": 0.0,
                                        "单价集": set(), "备注": [],
                                        "人材机编号": str(no or ""),
                                        "有补价": False, "子目": set()})
            slot["数量"] += n
            slot["合价"] += n * p
            slot["单价集"].add(round(p, 4))
            slot["子目"].add(code)
            if source == "copied_from_source":
                slot["有补价"] = True
            if note:
                slot["备注"].append(note)

    items = _build_items(agg)
    stats["直接费"] = round(stats["直接费"], 2)
    stats["补价影响"] = round(stats["补价影响"], 2)
    stats["未计价子目数"] = len(unpriced_units)
    groups = {}
    for cat in CATEGORY_ORDER:
        seg = [x for x in items if x["类别"] == cat]
        if seg:
            groups[cat] = {"数量": round(sum(x["数量"] for x in seg), 4),
                           "合价": round(sum(x["合价"] for x in seg), 2),
                           "行数": len(seg)}
    total = round(sum(x["合价"] for x in items), 2)
    return {"items": items, "groups": groups, "total": total,
            "trace": trace, "stats": stats}


def _build_items(agg: dict) -> list[dict]:
    """聚合槽 → 行；单价取库里的原值，多价时按数量加权并在备注说明。"""
    out = []
    for (cat, name, unit), s in agg.items():
        qty = round(s["数量"], 4)
        amount = round(s["合价"], 2)
        prices = sorted(s["单价集"])
        note = "；".join(dict.fromkeys(s["备注"]))
        if len(prices) > 1:
            price = round(amount / qty, 2) if qty else prices[0]
            multi = ("同名单价有 %d 个取值（%s～%s），本行单价为按数量加权平均；"
                     "合价 = Σ各子目数量×单价" % (
                         len(prices), format(prices[0], ".2f"),
                         format(prices[-1], ".2f")))
            note = multi if not note else note + "；" + multi
        else:
            price = prices[0] if prices else 0.0
        out.append({
            "类别": cat, "名称": name, "单位": unit,
            "数量": qty, "单价": round(price, 4), "合价": amount,
            "人材机编号": s["人材机编号"], "子目数": len(s["子目"]),
            "子目": sorted(s["子目"]),
            # 有补价的行：金额由补价算出（补价是源表/询价来的），不许标 computed
            "source": "copied_from_source" if s["有补价"] else "computed",
            "备注": note,
        })
    out.sort(key=lambda x: (CATEGORY_ORDER.index(x["类别"]), -x["合价"], x["名称"]))
    return out


def main() -> int:
    """自检：用一个真子目跑一遍，把 trace 与汇总打出来。"""
    code = sys.argv[1] if len(sys.argv) > 1 else "FJ17-5-17"
    bills = [{"清单": "自检", "定额编号": code, "定额量": 1.0, "基价": None, "状态": "OK"}]
    r = summarize(bills)
    print("库：%s（存在=%s）" % (r["stats"]["库"], r["stats"]["库存在"]))
    for t in r["trace"]:
        print("  %-6s %-10s %-4s 消耗量 %-10s × 定额量 %s = %s @ %s = %s"
              % (t["类别"], t["名称"][:10], t["单位"], t["消耗量"], t["定额量"],
                 t["数量"], t["单价"], t["金额"]))
    for g, v in r["groups"].items():
        print("  %s小计 %s（%d 行）" % (g, format(v["合价"], ",.2f"), v["行数"]))
    print("  合计 %s" % format(r["total"], ",.2f"))
    print("  锁册 %s / 未命中 %s" % (r["stats"]["锁册"], r["stats"]["未命中"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
