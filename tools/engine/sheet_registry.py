# -*- coding: utf-8 -*-
"""工作表 / 表段类型注册表（G1）。

解决两件事：
  1. 不再写死「表-04/表-08/表-11/表-12/表-13」这一套广联达江西审核书模板，
     改用「表名特征 + 列结构指纹」双重判定，兼容 广联达/鲁班/斯维尔/手工 的
     F.1.1 / F.1.2 / F.4 / G.1 / H / L.1 系列工作表名；
  2. **把「单价措施」与「总价措施」彻底分开**——历史上这两者被混成同一个
     「措施」，先后造成两次错误：
       * `audit_check` 把表-11 的「1 安全文明施工措施费 71,054.12」当父项，
         与子项 2+3 重复计入，算出 404,267.09（改按表-04 汇总行取才回到 333,212.97）；
       * 混口径复核 CSV 的「措施」列取表-04「措施项目合计」（含单价措施，
         滨江西路 161,748.25），与总价措施单项不是同一口径。
     因此本模块只提供「是什么」，不提供金额、不做定性。

列 key 约定（与 boq_xlsx.COLS 一致）：
    seq code name feature unit qty price amount base rate
"""
import re

KIND_BOQ = "清单-分部分项"
KIND_BOQ_MIXED = "清单-分部分项+单价措施"      # 表-08 型：一张表内含两个段
KIND_UNIT_MEASURE = "清单-单价措施"
KIND_LUMP_MEASURE = "清单-总价措施"
KIND_OTHER = "其他项目"
KIND_FEE_TAX = "规费税金"
KIND_OWNER_MAT = "甲供材"
KIND_SUMMARY = "汇总"
KIND_RESOURCE = "人材机"
KIND_UNKNOWN = "未知"

BOQ_KINDS = (KIND_BOQ, KIND_BOQ_MIXED, KIND_UNIT_MEASURE, KIND_LUMP_MEASURE)
MEASURE_KINDS = (KIND_UNIT_MEASURE, KIND_LUMP_MEASURE)
MEASURE_UNIT = "单价措施"
MEASURE_LUMP = "总价措施"

_RX_MIXED_BOQ = re.compile(r"(分部分项)")
_RX_MIXED_MEASURE = re.compile(r"(单价措施|技术措施|可计量措施)")

# 顺序敏感：先具体后一般
TITLE_RULES = [
    (KIND_UNIT_MEASURE, r"(F\s*\.?\s*1\s*\.?\s*2|单价措施|技术措施)"),
    (KIND_LUMP_MEASURE, r"(F\s*\.?\s*4|总价措施|组织措施)"),
    (KIND_BOQ, r"(F\s*\.?\s*1\s*\.?\s*1|分部分项)"),
    (KIND_OTHER, r"(G\s*\.?\s*1|其他项目)"),
    (KIND_OWNER_MAT, r"(L\s*\.?\s*1|发包人提供|甲供)"),
    (KIND_FEE_TAX, r"(规费|税金|H\s*\.?\s*1)"),
    (KIND_RESOURCE, r"(人材机|人工材料机械|材机汇总)"),
    (KIND_SUMMARY, r"(表\s*[-—－]?\s*0?[349]|汇总)"),
]
_TITLE_RE = [(k, re.compile(p)) for k, p in TITLE_RULES]

# 表段标题（清单表内部的分部/措施段）
SECTION_PATTERNS = [
    (KIND_UNIT_MEASURE, re.compile(r"(单价措施|技术措施|可计量措施)")),
    (KIND_LUMP_MEASURE, re.compile(r"(总价措施|组织措施)")),
    (KIND_BOQ, re.compile(r"^(分部分项|分部小计)")),
]


def _has(cols, *keys):
    return all(k in cols for k in keys)


def classify_sheet(title, cols):
    """返回 (类型码, 依据)。title 可为 None（无表名时纯靠列指纹）。"""
    if title:
        # 表-08 型：同一张表里「分部分项」与「单价措施」并存，必须按段再分，不能整表归一类
        if _RX_MIXED_BOQ.search(title) and _RX_MIXED_MEASURE.search(title):
            return KIND_BOQ_MIXED, "表名同时含分部分项与单价措施（表-08 型，按段细分）"
        for kind, rx in _TITLE_RE:
            if rx.search(title):
                return kind, "表名特征：%s" % title
    # 列结构指纹兜底
    if _has(cols, "code", "qty", "price", "amount") and "rate" not in cols and "base" not in cols:
        return KIND_BOQ, "列指纹：编码+工程量+单价+合价，无费率/基数"
    if ("base" in cols or "rate" in cols) and "qty" not in cols and "amount" in cols:
        return KIND_LUMP_MEASURE, "列指纹：有基数或费率、无工程量、有金额 → 总价措施型"
    if _has(cols, "qty", "price", "amount") and "code" not in cols:
        return KIND_RESOURCE, "列指纹：工程量+单价+合价、无编码 → 人材机型"
    if "name" in cols and "amount" in cols and "qty" not in cols:
        return KIND_SUMMARY, "列指纹：名称+金额、无工程量 → 汇总型"
    return KIND_UNKNOWN, "表名与列指纹均未命中"


_LEAD_SEQ = re.compile(
    r"^[\s\u3000]*"
    r"(?:[一二三四五六七八九十]+[、\.．]?|\([一二三四五六七八九十]+\)|（[一二三四五六七八九十]+）"
    r"|\d+[、\.．]|\(\d+\)|（\d+）|[A-Z][、\.．])?"
    r"[\s\u3000]*"
)


def classify_section(text, sheet_kind=None):
    """把清单表内的段标题（如「三 单价措施项目清单」）判成分部/单价措施/总价措施。

    * 带中文/阿拉伯序号的前缀先剥掉再判，否则「二 分部分项工程」会匹配失败；
    * 在「分部分项＋单价措施」混合表（表-08 型）里，裸标题「措施项目」指的是
      **单价措施**——因为表-08 只承载单价措施，总价措施在表-11。
      实测：滨江西路表-08 第 89 行标题就是「措施项目」，其后 39,298.02 元的
      单价措施被静默并进了分部分项（表-04「二 单价措施」正好 39,298.02）。
    """
    if not text:
        return None
    s = str(text).strip()
    if s in ("序号", "项目名称", "项目编码", "合计", "小计", "总计"):
        return None
    body = _LEAD_SEQ.sub("", s)
    # 合计/小计行不是段标题（「单价措施合计」「分部分项合计」都会命中下面的模式）
    if re.search(r"(合计|小计|总计)", body):
        return None
    for kind, rx in SECTION_PATTERNS:
        if rx.search(body):
            return kind
    if sheet_kind == KIND_BOQ_MIXED and re.search(r"措施", body):
        return KIND_UNIT_MEASURE
    return None


def measure_kind_of(*texts):
    """从表名/段名里取「单价措施」或「总价措施」；都不是返回 None。

    严禁返回泛称「措施」——调用方拿到 None 就必须继续往上追，不能默认成任一种。
    """
    for t in texts:
        if not t:
            continue
        s = str(t)
        if re.search(r"(单价措施|技术措施|可计量措施)", s):
            return MEASURE_UNIT
        if re.search(r"(总价措施|组织措施)", s):
            return MEASURE_LUMP
    return None


def amount_field(kind):
    """该类型表的金额该落到哪个字段（禁止把措施合计与总价措施混用同一字段）。"""
    return {
        KIND_BOQ: "boq_amount",
        KIND_BOQ_MIXED: "boq_or_unit_measure_amount（按段定）",
        KIND_UNIT_MEASURE: "measure_unit_price_amount",
        KIND_LUMP_MEASURE: "measure_lump_sum_amount",
        KIND_OTHER: "other_amount",
        KIND_FEE_TAX: "fee_tax_amount",
        KIND_OWNER_MAT: "owner_material_amount",
        KIND_SUMMARY: "summary_amount",
        KIND_RESOURCE: "resource_amount",
    }.get(kind, "unknown_amount")


def is_boq(kind):
    return kind in BOQ_KINDS


def describe(kind):
    return {
        KIND_BOQ: "分部分项工程量清单",
        KIND_BOQ_MIXED: "分部分项＋单价措施合表（表-08 型，按段细分）",
        KIND_UNIT_MEASURE: "单价措施（可计量措施，按量计价）",
        KIND_LUMP_MEASURE: "总价措施（按基数×费率计价，无工程量）",
        KIND_OTHER: "其他项目清单",
        KIND_FEE_TAX: "规费、税金",
        KIND_OWNER_MAT: "发包人提供材料设备",
        KIND_SUMMARY: "汇总表",
        KIND_RESOURCE: "人材机汇总",
        KIND_UNKNOWN: "未知",
    }.get(kind, kind)
