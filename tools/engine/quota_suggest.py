# -*- coding: utf-8 -*-
"""定额推荐（非历史套法）：清单编码/名称/特征 → 同专业定额库中的候选子目。

用途：历史套法（表-09）覆盖不到时（市政/安装/装饰、房建缺章），退一步给出**可核对的定额候选**，
由人确认后写入（界面/CLI 均标「推荐·待确认」，不得当作审定依据）。

专业→库映射（本机 sjms 定额库）：
    01 房建 → tj2005    02 装饰 → zs2005    03 安装 → az2005
    04 市政 → sz2006    05 园林 → yl2006
"""
from __future__ import annotations

import os
import re
import sqlite3
import sys
from dataclasses import dataclass

sys.path.insert(0, r"D:/dsh/计价软件/_pylibs2")

DB = r"D:/dsh/计价软件/out/sjms_quota.sqlite"

# 清单章 → 定额库（2013 房建附录把装饰并入 01：0108 起为装饰）
CHAPTER_LIB = {
    "0101": ("tj2005",), "0102": ("tj2005",), "0103": ("tj2005",), "0104": ("tj2005",),
    "0105": ("tj2005",), "0106": ("tj2005",), "0107": ("tj2005",),
    "0108": ("zs2005",), "0109": ("zs2005",), "0110": ("zs2005",),
    "0111": ("zs2005",), "0112": ("zs2005",), "0113": ("zs2005",),
    "0114": ("zs2005",), "0115": ("zs2005",), "0116": ("zs2005",),
}

# 房建章号（清单前 4 位）→ 定额编号前缀提示，用于收窄候选
CHAPTER_HINT = {
    "0101": ("A1",), "0102": ("A2",), "0103": ("A2", "A3"), "0104": ("A3",),
    "0105": ("A4",), "0106": ("A6",), "0107": ("A7",),
}

ALIAS = {
    "一般抹灰": "抹灰", "墙面抹灰": "抹灰面", "天棚抹灰": "天棚抹灰",
    "楼地面": "地面", "块料楼地面": "块料地面", "踢脚线": "踢脚",
    "油漆": "刷漆", "涂料": "刷涂料", "喷刷涂料": "刷涂料",
    "吊顶天棚": "天棚吊顶", "木门": "木门", "金属门": "金属门",
    "衬里": "衬里", "防腐": "防腐", "保温": "保温", "隔热": "保温",
    # 园林（2006/2023 书语序与清单不同）
    "栽植乔木": "乔木 栽植", "栽植灌木": "灌木 栽植", "栽植花卉": "花卉 栽植",
    "栽植色带": "色带 栽植", "铺种草坪": "草坪 铺种", "起挖": "起挖",
    "砍伐": "伐树", "挖树根": "挖树根", "树木支撑": "支撑",
    "园路": "园路", "园桥": "园桥", "假山": "假山", "驳岸": "驳岸",
    # 市政（清单语 ↔ 定额语）
    "回填方": "回填土 填方", "余方弃置": "运土 外运", "挖一般土方": "人工挖土方 机械挖土方",
    "水泥混凝土路面": "混凝土路面", "沥青混凝土路面": "沥青混凝土 路面",
    "人行道块料铺设": "块料铺设 人行道", "管道铺设": "管道安装 铺设",
    "井盖": "井盖 井座", "雨水口": "雨水口 进水口", "箱涵": "箱涵 涵洞",
    "桥面铺装": "桥面铺装", "顶管": "顶管 顶进", "拉管": "拉管 拖管",
    "路缘石": "侧石 缘石", "树池": "树池 树穴",
    "路床（槽）整形": "路床碾压 整形 碾压检验", "路床(槽）整形": "路床碾压 整形 碾压检验",
    "碎石垫层": "碎石垫层 垫层", "混凝土垫层": "混凝土垫层 垫层",
    "砂浆锚杆": "砂浆锚杆 锚杆", "照明设施": "照明灯具 灯具安装",
    "客土喷播": "喷播 客土", "清理浮石": "清理 石方",
    # 市政措施项目（0413）与园林伐木类
    "顶升、提升装置": "液压 提升", "大型设备专用机具": "机械 机具",
    "焊接工艺评定": "焊接", "防护棚": "防护 棚", "胎（模）具": "胎具 模具",
    "特殊地区施工增加": "增加费", "安装与生产同时进行": "增加费",
    "挖树根": "掘树根 挖树蔸", "砍挖灌木": "砍挖 灌木", "砍挖竹": "砍伐 竹",
    "砍挖芦苇": "割 芦苇", "清除地被": "清除 草皮 地被",
    "种植土回（换）填": "种植土 回填土 换土", "绿地起坡造型": "起坡 造型 堆土",
    "屋顶花园基底处理": "屋顶花园 排水板 种植土", "垂直墙体绿化种植": "垂直绿化 绿化墙",
    "植草砖内植草": "植草 草砖 喷播", "喷灌配件安装": "喷灌 立管 喷头",
    "踏（蹬）道": "踏步 阶沿石", "栈道": "栈道 园桥 木栈道",
    "满(散)铺砂卵石护岸": "护岸 卵石", "框格花木护坡": "护坡 框格",
}

NEGATIVE = ("清除", "拆除", "剔凿", "修补", "运输", "运距")

NOISE = re.compile(r"[（）()【】\[\]，,。;；:：、/\-—\s]|以内|以上|不大于|不小于")


def _tokens(text: str) -> set[str]:
    t = NOISE.sub(" ", (text or "").upper())
    out = set()
    for w in re.split(r"\s+", t):
        if len(w) >= 2:
            out.add(w)
    return out


# 章 → 册 的**软匹配**（只加分不过滤）：实测硬过滤会降覆盖，加分则提升排序
SZ_VOL = {"0401": "一", "0402": "二", "0403": "三", "0404": "四", "0405": "五",
          "0406": "六", "0407": "七", "0408": "八", "0409": "九", "0410": "十",
          "0411": "十一", "0413": "十一"}


def _suggest_from_ocr(code9: str, name: str, feature: str, k: int, unit_hint: str,
                      db: str, book: str) -> list["Suggest"]:
    """用 OCR 出来的定额书条目做匹配（市政/园林）。"""
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        sql = ("SELECT 编号, 名称, 单位, 册, 页, ifnull(基价,0) FROM quota_book "
               "WHERE 书=? AND trim(ifnull(名称,''))<>''")
        rows = con.execute(sql, (book,)).fetchall()
        # 第二梯队：未通过严格门禁的原表条目（标「候选·待核实」，分数打折）
        cand_rows = con.execute(
            "SELECT 编号, 名称, 单位, 册, 页 FROM quota_book_cand "
            "WHERE 书=? AND trim(ifnull(名称,''))<>'' LIMIT 3000", (book,)).fetchall()
    except sqlite3.OperationalError:
        rows = []
    finally:
        con.close()
    if not rows:
        return []
    try:
        from rapidfuzz import fuzz
    except Exception:
        fuzz = None
    exp = name or ""
    for _a, _b in ALIAS.items():
        if _a in exp:
            exp += " " + _b
    want = _tokens(exp)
    best = []
    for code, nm, unit, vol, page, base, tier in ([(c, n, u, v, p, b, "生产") for c, n, u, v, p, b in rows]
                                           + [(c, n, u, v, p, 0.0, "候选") for c, n, u, v, p in cand_rows]):
        sc = fuzz.token_set_ratio(exp, nm) * 0.8 if fuzz else 50.0
        if tier == "候选":
            sc -= 10
        if unit_hint and unit and unit_hint in unit:
            sc += 10
        if base and float(base) > 0:      # 有价优先（能算钱才是可用）
            sc += 30
        core = (name or "").strip()       # 清单名整体出现在定额名里 → 强信号
        verbatim = len(core) >= 2 and core in nm
        alias_verbatim = any(len(a) >= 2 and a in nm for a in exp.split())
        if verbatim or alias_verbatim:
            sc += 20 if (base and float(base) > 0) else 10   # 无价条目不加满额度
        # 字面重合度过低 → 视为弱相关，砍分（用字符集合，不用词语边界）
        if not (verbatim or alias_verbatim):
            cs = {ch for ch in exp if "\u4e00" <= ch <= "\u9fff"}
            if cs:
                overlap = len(cs & set(nm)) / len(cs)
                if overlap < 0.5:
                    sc *= 0.55
        if _act_mismatch(core, nm):
            sc -= 25
        if sc < 0:
            sc = 0.0
        if sc > 100:
            sc = 100.0
        src = ("定额库:%s" % book) if not vol and not page else \
              ("%s %s %s册 p%s" % ("定额书" if tier == "生产" else "候选(待核实)",
                                   book, vol, page))
        best.append(Suggest(code, nm, unit or "", float(base or 0), round(sc, 1), src))
    best.sort(key=lambda x: -x.score)
    return best[:k]


# 动作互斥组：清单说"清理/挖"，定额说"镶贴/饰面" → 明显不同工种
_ACT_GROUPS = [
    ("清理|挖|掘|凿|拆除|破除", "镶贴|饰面|大理石|花岗岩|油漆|涂刷|抹灰"),
    ("栽植|种植|养护", "制作|安装|拆除"),
]


def _act_mismatch(name: str, quota: str) -> bool:
    for a, b in _ACT_GROUPS:
        if re.search(a, name or "") and re.search(b, quota or ""):
            return True
        if re.search(b, name or "") and re.search(a, quota or ""):
            return True
    return False


def _suggest_fallback(books, name: str, k: int, unit_hint: str, db: str) -> list["Suggest"]:
    """同专业内放宽检索：只要名称相似就返回，明确标注为异版参照。"""
    try:
        from rapidfuzz import fuzz
    except Exception:
        return []
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    out: list[Suggest] = []
    try:
        for book in books:
            rows = con.execute(
                "SELECT 编号, 名称, 单位, 册, 页, ifnull(基价,0) FROM quota_book "
                "WHERE 书=? AND ifnull(基价,0)>0", (book,)).fetchall()
            for code, nm, unit, vol, page, base in rows:
                sc = fuzz.token_set_ratio(name or "", nm or "") * 0.85
                if unit_hint and unit and unit_hint in unit:
                    sc += 5
                sc -= 15
                if sc > 45:          # 参照项一律不得进入"可用"档（≥50）
                    sc = 45.0
                if sc < 20:
                    continue
                out.append(Suggest(code, nm, unit or "", float(base or 0), round(sc, 1),
                                   "参照(异版):%s %s册 p%s" % (book, vol or "-", page)))
    finally:
        con.close()
    out.sort(key=lambda x: -x.score)
    return out[:k]


@dataclass
class Suggest:
    quota: str
    name: str
    unit: str
    base: float
    score: float
    src: str = ""      # 来源：定额库名 或 定额书OCR(册/页)
    labor: float = 0.0   # 人工费（2017 库有）
    mech: float = 0.0    # 机械费（2017 库有）


def suggest(code9: str, name: str, feature: str = "", k: int = 5,
            unit_hint: str = "", db: str = DB, edition: str = "") -> list[Suggest]:
    libs = CHAPTER_LIB.get(code9[:4]) or ({"01": ("tj2005",), "02": ("zs2005",),
                                          "03": ("az2005",)}.get(code9[:2]))
    if not libs:
        # 04 市政 / 05 园林：神机妙算库名称加密，改用定额书 OCR 结果（quota_book_ocr）
        # 05 园林：优先 2006 版（与 yl2006 库同版），没有才用 2023 版（异版，仅参考）
        books = {"04": ("市政2006", "市政", "市政2002", "市政养护2002", "轨道2012"),
                 "05": ("园林2006", "园林2023", "仿古园林2000"),
                 "01": ("房建2004", "房建", "房建2001", "修缮2000"),
                 "02": ("房建2004", "房建", "房建2001", "修缮2000"),
                 "03": ("安装2004", "安装", "安装2001")}.get(code9[:2])
        if not books:
            # 补充编码（AB/BB/08 等）与不识别前缀：按名称判断专业后兜底检索
            nm0 = name or ""
            if any(k in nm0 for k in ("管道", "电缆", "配管", "配线", "桥架", "阀门", "水泵")):
                books = ("安装2004", "安装", "安装2001")
            elif any(k in nm0 for k in ("树", "草", "花", "苗", "园路", "绿篱")):
                books = ("园林2006", "园林2023", "仿古园林2000")
            elif any(k in nm0 for k in ("路面", "管道", "沟槽", "顶管", "人行道", "侧石")):
                books = ("市政2006", "市政", "市政2002", "市政养护2002")
            else:
                books = ("房建2004", "房建", "房建2001")
        if not books:
            return []
        if edition:
            books = tuple(b for b in books if edition in b) or books
        merged: list[Suggest] = []
        for book in books:
            merged.extend(_suggest_from_ocr(code9, name, feature, k, unit_hint, db, book))
        merged.sort(key=lambda x: -x.score)
        if merged and merged[0].score >= 50:
            return merged[:k]
        # 兜底：同专业全库纯相似度检索，结果标注「参照(异版)」，分数 −15
        extra = _suggest_fallback(books, name, k, unit_hint, db)
        merged.extend(extra)
        merged.sort(key=lambda x: -x.score)
        return merged[:k]
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        hints = CHAPTER_HINT.get(code9[:4], ())
        sql = "SELECT 编号, 名称, 单位, 基价 FROM quota WHERE 库 IN (%s)" % ",".join("?" * len(libs))
        args: list = list(libs)
        if hints:
            sql += " AND (" + " OR ".join("编号 LIKE ?" for _ in hints) + ")"
            args += [h + "%" for h in hints]
        rows = con.execute(sql, args).fetchall()
    finally:
        con.close()
    _expanded = name or ""
    for _a, _b in ALIAS.items():
        if _a in _expanded:
            _expanded += " " + _b
    want = _tokens(_expanded + " " + feature)
    if not want:
        return []
    try:
        from rapidfuzz import fuzz
    except Exception:
        fuzz = None

    def readable(t: str) -> bool:
        if not t:
            return False
        cjk = sum(1 for ch in t if "\u4e00" <= ch <= "\u9fff")
        return cjk >= max(2, len(t) * 0.25)

    def bigrams(t: str) -> set[str]:
        t = NOISE.sub("", t or "")
        return {t[i:i + 2] for i in range(len(t) - 1)} or {t}

    want_bg = bigrams(_expanded)

    def scorer(t: str, unit: str) -> float:
        if not readable(t):
            return 0.0
        base = max(fuzz.token_set_ratio(_expanded, t),
                   fuzz.partial_ratio(_expanded, t)) if fuzz else 60.0
        hit = sum(1 for w in want if w in t) / max(len(want), 1)
        bg = want_bg & bigrams(t)
        bg_score = len(bg) / max(len(want_bg), 1)
        unit_bonus = 10.0 if unit and unit == unit_hint else 0.0
        penalty = 0.0
        for w in NEGATIVE:
            if w in t and w not in (name or ""):
                penalty += 12.0
        return max(0.0, base * 0.45 + hit * 25 + bg_score * 20 + unit_bonus - penalty)

    cands = [Suggest(q[0], q[1] or "", q[2] or "", float(q[3] or 0),
                     round(scorer(q[1] or "", q[2] or ""), 1), "定额库:" + ",".join(libs))
             for q in rows]
    # 追加旧序列库/定额书条目（2004/2017 库语汇更贴近 2013 清单）
    for book in {"01": ("房建2004", "房建", "房建2001", "修缮2000"),
                 "02": ("房建2004", "房建", "房建2001", "修缮2000"),
                 "03": ("安装2004", "安装", "安装2001")}.get(code9[:2], ()):
        if edition and edition not in book:
            continue
        for got in _suggest_from_ocr(code9, name, feature, k, unit_hint, db, book):
            cands.append(got)
    cands.sort(key=lambda s: -s.score)
    return cands[:k]


def suggest_2017(code9: str, name: str, k: int = 5, unit_hint: str = "", db: str = DB):
    """2017/2023 定额检索（quota_2017_full：基价+人工费+材料费+机械费）。"""
    import sqlite3 as _sq
    try:
        from rapidfuzz import fuzz
    except Exception:
        return []
    book = {"01": "房建", "02": "房建", "03": "安装", "04": "市政", "05": "市政"}.get(code9[:2], "")
    con = _sq.connect(f"file:{db}?mode=ro", uri=True)
    try:
        rows = con.execute(
            "SELECT 编号, 名称, 单位, 基价, 人工费, 机械费 FROM quota_2017_full "
            "WHERE (?='' OR 书=?)", (book, book)).fetchall()
    finally:
        con.close()
    out = []
    for no, nm, unit, base, labor, mech in rows:
        if not nm or len(nm) < 4:
            continue
        sc = fuzz.token_set_ratio(name or "", nm) * 0.8
        if unit_hint and unit and unit_hint in unit:
            sc += 10
        if (name or "") and name in nm:
            sc += 15
        out.append(Suggest(no, nm, unit or "", float(base or 0), round(sc, 1),
                           "2017定额库:%s" % book, labor=float(labor or 0),
                           mech=float(mech or 0)))
    out.sort(key=lambda x: -x.score)
    return out[:k]
