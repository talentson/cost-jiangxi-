# -*- coding: utf-8 -*-
"""单位闸门的单一事实源：基础单位集、复合单位判定、可归一换算。

约定：
  * 基础单位（BASE）= 可计量量纲 ∪ 合法非标准计量（套/件/株/樘…）。
  * 复合单位只认「分子/分母」且两端都落在 BASE（元/t·km 取分子 t）。
  * 认不出就报 UNIT_UNRECOGNIZABLE —— 不许默默当合法，否则白名单变万能桶。
"""
import re
import thesaurus as T

# 可计量量纲 + 合法非标准计量（2026-11-12 扩：苗木/零星件，原白名单只有建材量纲）
BASE = {"t", "kg", "m3", "m2", "m", "mm", "mm2", "l", "kWh",
        "个", "套", "组", "台", "台班", "桶", "卷", "块", "千块", "百块", "百米", "千根", "根",
        "张", "副", "樘", "只", "对", "片", "座", "株", "芽", "丛", "节", "支", "箱",
        "棵", "束", "盆", "袋", "包", "筒", "盘", "捆", "月", "次", "项", "天", "工日", "台日", "台月"}

# 归一换算：(原文单位 → 基准单位, price_norm = price × k)
CONV = {"t": ("kg", 0.001), "kg": ("kg", 1.0), "斤": ("kg", 2.0),
        "千块": ("块", 0.001), "百块": ("块", 0.01), "块": ("块", 1.0),
        "百米": ("m", 0.01), "m": ("m", 1.0), "mm": ("m", 0.001),
        "千根": ("根", 0.001), "根": ("根", 1.0),
        "m3": ("m3", 1.0), "l": ("m3", 1000.0), "m2": ("m2", 1.0)}

RE_COMPOUND = re.compile(r"^([a-zA-Z0-9\u4e00-\u9fa5³²/·\.]+)\s*/\s*([a-zA-Z0-9\u4e00-\u9fa5³²/·\.]+)$")


def unit_ok(unit):
    """→ (是否可识别, 归一单位, 原因码)。空 → UNIT_MISSING；认不出 → UNIT_UNRECOGNIZABLE。"""
    raw = (unit or "").strip()
    if not raw or raw in {"/", "-", "—", "无", "无价"}:
        return False, None, "UNIT_MISSING"
    s = raw.replace("元", "").replace(" ", "").replace("?", "").strip("／/·.,;；。、)]）(")
    if not s:
        return False, None, "UNIT_MISSING"
    u = T.norm_unit(s)
    if u in BASE:
        return True, u, ""
    m = RE_COMPOUND.match(s)
    if m:
        a, b = T.norm_unit(m.group(1)), T.norm_unit(m.group(2))
        if a in BASE and b in BASE:
            return True, a, ""
    return False, None, "UNIT_UNRECOGNIZABLE"
