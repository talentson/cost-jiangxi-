# -*- coding: utf-8 -*-
"""定额换算接口（统一注册）：混凝土/砂浆标号、预拌⇄现拌、模板工程量、养护方式。

关键事实（来自资源库 gbq4_library.resources）：
  混凝土：name=族名（如「砾石混凝土」），unit=「C20/10」（等级/粒径），price=单价
  砂浆  ：name=类型（如「混合砂浆」），unit=「M5」（标号），price=单价
所以「换标号」= 改 unit + 重取 price，不是改 name。

规则来源：《江西17序列定额章节说明》CHM 已解析（91 处「换算」文本），
典型表述：「混凝土按预拌混凝土编制，采用现场搅拌时…将定额中的预拌混凝土换算成现拌混凝土，
再执行现场搅拌混凝土调整费项目」「本章定额中砂浆均按预拌干混砂浆编制」。
"""
from __future__ import annotations

import os
import re
import sqlite3

ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out"))
LIB = os.path.join(ROOT, "gbq4_library.sqlite")

GRADE_C = re.compile(r"(C\d{2,3})")
GRADE_M = re.compile(r"\b(M\s?\d{1,2}(?:\.\d)?)\b")
SIZE = re.compile(r"/(\d{1,3})")
DRY = ("预拌", "商品", "干混")
WET = ("现拌", "现浇", "现场搅拌")


def _load() -> tuple[dict, dict]:
    """返回 (混凝土索引, 砂浆索引)：{(族前缀, 等级): 单价}。"""
    if not os.path.isfile(LIB):
        return {}, {}
    con = sqlite3.connect(f"file:{LIB}?mode=ro", uri=True)
    c_idx, m_idx = {}, {}
    try:
        for name, unit, price in con.execute(
                "SELECT name, ifnull(unit,''), price FROM resources WHERE price>0"):
            g = GRADE_C.search(unit or "")
            if g and "混凝土" in name:
                sz = SIZE.search(unit or "")
                key = (name.strip(), g.group(1), sz.group(1) if sz else "")
                c_idx.setdefault(key, float(price))
                continue
            gm = GRADE_M.search((unit or "") + " " + (name or ""))
            if gm and "砂浆" in name:
                key = (name.strip(), gm.group(1).replace(" ", ""))
                m_idx.setdefault(key, float(price))
    finally:
        con.close()
    return c_idx, m_idx


C_IDX, M_IDX = _load()


# ---------------------------------------------------------------- 规则 1/2：换标号

def _clean_family(name: str) -> str:
    """从材料名中提取族关键词：去预拌/商品/等级/粒径/规格。"""
    t = re.sub(r"(预拌|商品|现拌|现浇|泵送|非泵送)", "", name or "")
    t = re.sub(r"C\d{2,3}", "", t)
    t = re.sub(r"[\d/\.\s（）()]+", "", t)
    return t.strip()


def _family_base_price(fam_kw: str, grade: str, size: str = "") -> float | None:
    """查某族某等级的「基准价」（资源库出厂价），同族同等级多价时取中位数。"""
    key = _clean_family(fam_kw)
    hits = []
    for (fam, grad, sz), price in C_IDX.items():
        if grad != grade:
            continue
        if size and sz and sz != size:
            continue
        fam_clean = _clean_family(fam)
        if key and fam_clean:
            if not (key in fam_clean or fam_clean in key):
                continue
        elif not fam_clean:
            continue
        hits.append(price)
    if not hits:
        return None
    hits.sort()
    return hits[len(hits) // 2]


def concrete_grade(item, new_grade: str, method: str = "差价") -> dict:
    """混凝土换等级。

    规则要点：定额里的「预拌混凝土」单价含运输/泵送等附加费，直接换成资源库
    出厂价会低估。故按「等级差价法」：新价 = 原价 + (新等级基准价 − 原等级基准价)，
    保留该材料自身的附加费（运输、泵送等）。
    """
    changed, missing = [], []
    for c in item.consumptions:
        if c.kind != "材料" or "混凝土" not in c.name:
            continue
        g = GRADE_C.search(c.name) or GRADE_C.search(c.unit or "")
        if not g:
            continue
        old = g.group(1)
        if old == new_grade:
            continue
        size = ""
        m = SIZE.search(c.unit or "")
        if m:
            size = m.group(1)
        fam_kw = c.name.replace("预拌", "").replace("商品", "").strip()
        base_old = _family_base_price(fam_kw, old, size)
        base_new = _family_base_price(fam_kw, new_grade, size)
        if base_old is None or base_new is None:
            missing.append("%s→%s（缺基准价 old=%s new=%s）"
                           % (c.name, new_grade, base_old, base_new))
            continue
        attach = round(float(c.price) - base_old, 2)     # 该材料自身的附加费
        new_price = round(base_new + attach, 2)
        changed.append({"材料": c.name, "等级": "%s→%s" % (old, new_grade),
                        "原价": c.price, "基准价": "%.2f→%.2f" % (base_old, base_new),
                        "附加费": attach, "新价": new_price})
        c.price = new_price
    return {"规则": "混凝土换等级", "参数": new_grade, "替换": changed, "缺失": missing}


def mortar_grade(item, new_grade: str, keep_type: bool = True) -> dict:
    """砂浆换标号：类型（混合/水泥）不变，标号替换。"""
    ng = new_grade.upper().replace(" ", "")
    changed, missing = [], []
    for c in item.consumptions:
        if c.kind != "材料" or "砂浆" not in c.name:
            continue
        g = GRADE_M.search(c.name) or GRADE_M.search(c.unit or "")
        if not g:
            continue
        old = g.group(1).replace(" ", "")
        if old == ng:
            continue
        fam = c.name
        hit = M_IDX.get((fam, ng))
        if hit is None:
            for (f2, gr), price in M_IDX.items():
                if gr == ng and (f2 in c.name or c.name in f2):
                    hit = price
                    fam = f2
                    break
        if hit is None:
            missing.append("%s→%s" % (c.name, ng))
            continue
        changed.append({"材料": c.name, "标号": "%s→%s" % (old, ng),
                        "原价": c.price, "新价": hit, "资源": fam})
        c.price = float(hit)
    return {"规则": "砂浆换标号", "参数": ng, "替换": changed, "缺失": missing}


# ---------------------------------------------------------------- 规则 3/4：预拌⇄现拌

def to_site_mixed(item, drop_stirrer: bool = True) -> dict:
    """预拌混凝土/干混砂浆 → 现场搅拌：材料名去掉「预拌/干混」，并扣除搅拌机械台班。

    规则依据：「将定额中的预拌混凝土换算成现拌混凝土，再执行现场搅拌混凝土调整费项目」；
    「砂浆材料单价换算以及扣除干混砂浆罐式搅拌机台班」。
    """
    changed, dropped = [], []
    for c in item.consumptions:
        if c.kind != "材料":
            continue
        if any(k in c.name for k in DRY):
            new_name = c.name
            for k in DRY:
                new_name = new_name.replace(k, "")
            changed.append({"材料": c.name, "改为": new_name, "原价": c.price})
            c.name = new_name
        # 混凝土/砂浆的等级可能在 unit 里
        elif any(k in (c.unit or "") for k in DRY):
            changed.append({"材料": c.name, "改为": c.name, "原价": c.price,
                            "说明": "单位含预拌标记"})
    if drop_stirrer:
        keep = []
        for c in item.consumptions:
            if c.kind == "机械" and ("搅拌机" in c.name and ("干混" in c.name or "罐式" in c.name)):
                dropped.append({"机械": c.name, "台班": c.qty, "单价": c.price})
                continue
            keep.append(c)
        item.consumptions = keep
    return {"规则": "预拌→现场搅拌", "替换": changed, "扣除机械": dropped,
            "说明": "另需按当地规定计取「现场搅拌混凝土调整费」"}


# ---------------------------------------------------------------- 规则 5：模板工程量

def formwork_qty(concrete_qty: float, ratio: float) -> dict:
    """模板工程量 = 混凝土体积 × 模板含量（接触面积系数）。

    ratio 由模板含量表或经验值提供（如矩形梁 8~10 m2/m3），
    本函数只做换算与留痕，不臆造系数。
    """
    q = round(float(concrete_qty or 0) * float(ratio or 0), 4)
    return {"模板工程量": q, "说明": "%g m3 × %g m2/m3 = %g m2"
            % (concrete_qty or 0, ratio or 0, q), "系数来源": "需按模板含量表取值"}


# ---------------------------------------------------------------- 规则 6：养护方式

def curing_swap(item, to_film: bool = True, film_per_m2: float = 0.25) -> dict:
    """草袋养护 → 薄膜养护：去草袋、加水，薄膜按 m2 用量计。"""
    if not to_film:
        return {"规则": "养护方式", "替换": [], "说明": "保持草袋养护"}
    changed = []
    for c in item.consumptions:
        if c.kind == "材料" and "草袋" in c.name:
            changed.append({"材料": c.name, "改为": "塑料薄膜", "原量": c.qty})
            c.name = "塑料薄膜"
            c.qty = c.qty * 0.0 + film_per_m2
    return {"规则": "草袋→薄膜养护", "替换": changed,
            "说明": "薄膜用量按 %.2f m2/m2 计，草袋用量归零" % film_per_m2}


# ---------------------------------------------------------------- 校验

def verify() -> int:
    import importlib.util
    here = os.path.dirname(os.path.abspath(__file__))
    spec = importlib.util.spec_from_file_location("q17", os.path.join(here, "quota2017_calc.py"))
    q17 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(q17)

    print("=== 校验 1：混凝土换等级的单调性（C20<C25<C30<C35）===")
    fam_prices = {}
    for (fam, grad, sz), p in C_IDX.items():
        fam_prices.setdefault((fam, sz), {})[grad] = p
    ok = bad = 0
    for key, grades in list(fam_prices.items())[:40]:
        seq = [(g, grades[g]) for g in ("C20", "C25", "C30", "C35") if g in grades]
        if len(seq) < 2:
            continue
        mono = all(seq[i][1] <= seq[i + 1][1] for i in range(len(seq) - 1))
        ok += 1 if mono else 0
        bad += 0 if mono else 1
        if not mono:
            print("   ❌", key, seq)
    print("   单调递增: %d 组通过 / %d 组异常" % (ok, bad))

    print("=== 校验 2：砂浆换标号的单调性（M2.5<M5<M7.5<M10）===")
    mfam = {}
    for (fam, grad), p in M_IDX.items():
        mfam.setdefault(fam, {})[grad] = p
    ok2 = bad2 = 0
    for fam, grades in mfam.items():
        seq = [(g, grades[g]) for g in ("M2.5", "M5", "M7.5", "M10") if g in grades]
        if len(seq) < 2:
            continue
        mono = all(seq[i][1] <= seq[i + 1][1] for i in range(len(seq) - 1))
        ok2 += 1 if mono else 0
        bad2 += 0 if mono else 1
        if not mono:
            print("   ❌", fam, seq)
    print("   单调递增: %d 组通过 / %d 组异常" % (ok2, bad2))
    return 0


# ---------------------------------------------------------------- 规则 7：按配合比表换算

def mix_price(grade: str, db: str = None) -> dict | None:
    """从 quota_mix（2017 附录二配合比表）算某标号混凝土的材料单价。"""
    import sqlite3 as _sq
    path = db or os.path.join(ROOT, "sjms_quota.sqlite")
    if not os.path.isfile(path):
        return None
    con = _sq.connect(f"file:{path}?mode=ro", uri=True)
    try:
        # 同一标号在多张表（不同骨料/粒径/泵送）里都有，必须先按页分组，不能全量累加
        pages = [r[0] for r in con.execute(
            "SELECT DISTINCT 页 FROM quota_mix WHERE 标号=? AND 单价>0 AND 用量>0 ORDER BY 页",
            (grade,))]
        best = None
        for pg in pages:
            rows = con.execute(
                "SELECT 材料, 单位, 单价, 用量 FROM quota_mix "
                "WHERE 标号=? AND 页=? AND 单价>0 AND 用量>0", (grade, pg)).fetchall()
            if len(rows) < 3:
                continue
            total = sum(float(p) * float(q) for _n, _u, p, q in rows)
            # 合理区间：混凝土材料单价 80~600 元/m3
            if not (80 <= total <= 600):
                continue
            if best is None or abs(total - 220) < abs(best["材料单价"] - 220):
                best = {"标号": grade, "材料单价": round(total, 2),
                        "明细": [{"材料": n, "单位": u, "单价": p, "用量": q,
                                  "金额": round(float(p) * float(q), 2)} for n, u, p, q in rows]}
        return best
    except _sq.OperationalError:
        return None
    finally:
        con.close()


def concrete_grade_by_mix(item, new_grade: str) -> dict:
    """按配合比表换算混凝土标号：用目标标号的材料组成单价替换子目里的混凝土单价。

    两种模式自动选择：
      1) 子目混凝土单价已知附加费（预拌/运输）→ 差价法（保留附加）；
      2) 无附加信息 → 直接用配合比算出的材料单价。
    """
    mp = mix_price(new_grade)
    if not mp:
        return {"规则": "按配合比换标号", "参数": new_grade, "替换": [],
                "缺失": ["配合比表无 %s" % new_grade]}
    changed = []
    for c in item.consumptions:
        if c.kind != "材料" or "混凝土" not in c.name:
            continue
        old_price = float(c.price or 0)
        new_price = mp["材料单价"]
        # 若原价显著高于配合比价，差额视为运输/泵送等附加，保留之
        attach = round(old_price - new_price, 2)
        if 0 < attach <= old_price * 0.6:
            new_price = round(new_price + attach, 2)
            mode = "配合比+附加费(%.2f)" % attach
        else:
            mode = "配合比直取"
        changed.append({"材料": c.name, "原价": old_price, "新价": new_price,
                        "配合比价": mp["材料单价"], "模式": mode})
        c.price = new_price
    return {"规则": "按配合比换标号", "参数": new_grade,
            "配合比明细": mp["明细"], "替换": changed, "缺失": []}


def verify_mix() -> int:
    """校验：配合比算出的单价 vs 资源库同标号价，量级是否一致。"""
    grades = ["C20", "C25", "C30", "C35"]
    print("=== 配合比 vs 资源库（同标号）===")
    for g in grades:
        mp = mix_price(g)
        base = _family_base_price("混凝土", g)
        if mp and base:
            diff = (mp["材料单价"] - base) / base * 100
            print("   %-4s 配合比 %7.2f｜资源库 %7.2f｜差 %+.1f%%" % (g, mp["材料单价"], base, diff))
        else:
            print("   %-4s 数据缺失（配合比 %s / 资源库 %s）" % (g, bool(mp), base))
    return 0
