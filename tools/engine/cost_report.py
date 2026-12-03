# -*- coding: utf-8 -*-
"""造价结果导出：把 full_cost / compute_multi 的结果写成可交付的多表簿。"""
from __future__ import annotations

import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out"))


def export(result: dict, path: str) -> str:
    from openpyxl import Workbook
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    from tools.engine.cost_collect import _sheet
    wb = Workbook()
    wb.remove(wb.active)

    # 1) 造价汇总
    summary = []
    keys = [("分部分项", "分部分项工程费"),
            ("材料价差合计", "材料价差（只计税）"), ("措施一(脚手架/模板)", "单价措施费（脚手架/模板）"),
            ("措施二(垂直运输等)", "单价措施（垂直运输/机械/降水）"),
            ("总价措施费", "总价措施费"), ("其他项目", "其他项目费"),
            ("企业管理费", "企业管理费"), ("利润", "利润"), ("规费", "规费"),
            ("税前造价", "税前工程造价"), ("税前工程造价", "税前工程造价"),
            ("税金", "税金 / 增值税"), ("工程总造价", "工程总造价"),
            ("费用合计", "费用合计"), ("下浮率%", "下浮率(%)"),
            ("下浮后总造价", "下浮后总造价")]
    seen = set()
    for k, label in keys:
        if k in result and label not in seen:
            v = result[k]
            summary.append({"项目": label, "金额/数值": v})
            seen.add(label)
    _sheet(wb, "造价汇总", summary, ["项目", "金额/数值"])

    # 2) 分专业（多专业项目）
    if result.get("分专业"):
        rows = []
        for p in result["分专业"]:
            rows.append({"单位工程": p.get("单位工程"), "专业": p.get("专业"),
                         "分部分项": p.get("分部分项"), "人工费": p.get("人工费"),
                         "机械费": p.get("机械费"), "总价措施费": p.get("总价措施费"),
                         "企业管理费": p.get("企业管理费"), "利润": p.get("利润"),
                         "规费": p.get("规费"), "税前工程造价": p.get("税前工程造价")})
        _sheet(wb, "分专业", rows,
               ["单位工程", "专业", "分部分项", "人工费", "机械费", "总价措施费",
                "企业管理费", "利润", "规费", "税前工程造价"])

    # 3) 清单明细
    if result.get("清单明细"):
        rows = []
        for x in result["清单明细"]:
            rows.append({"清单": x.get("清单"), "定额编号": x.get("定额编号"),
                         "定额量": x.get("定额量"), "基价": x.get("基价"),
                         "人工费": x.get("人工费"), "材料费": x.get("材料费"),
                         "机械费": x.get("机械费"), "合价": x.get("合价"),
                         "管理费": x.get("管理费"), "利润": x.get("利润"),
                         "综合单价": x.get("综合单价"), "状态": x.get("状态")})
        _sheet(wb, "清单明细", rows,
               ["清单", "定额编号", "定额量", "基价", "人工费", "材料费", "机械费",
                "合价", "管理费", "利润", "综合单价", "状态"])

    # 3.5) 材料价差（若清单明细里带出）
    diff_rows = []
    for x in (result.get("清单明细") or []):
        for d in (x.get("价差明细") or []):
            diff_rows.append({"子目": x.get("定额编号"), "材料": d.get("材料"),
                              "单位": d.get("单位"), "定额基准价": d.get("定额基准价"),
                              "信息价(含税)": d.get("信息价(含税)"),
                              "信息价(除税)": d.get("信息价"),
                              "税率%": d.get("税率"), "用量": d.get("用量"),
                              "价差金额": d.get("价差金额"), "状态": d.get("状态")})
    if diff_rows:
        _sheet(wb, "材料价差", diff_rows,
               ["子目", "材料", "单位", "定额基准价", "信息价(含税)", "信息价(除税)",
                "税率%", "用量", "价差金额", "状态"])

    # 4) 措施明细
    m1 = (result.get("措施一明细") or {}).get("措施项目") or []
    m2 = (result.get("措施二明细") or {}).get("措施二") or []
    rows = []
    for x in m1:
        rows.append({"类别": "措施一", "项目": x.get("名称"), "子目": x.get("子目"),
                     "定额量": x.get("定额量"), "基价": x.get("基价"),
                     "合价": x.get("合价"), "人工费": x.get("人工费"), "依据": x.get("依据")})
    for x in m2:
        rows.append({"类别": "措施二", "项目": x.get("项"), "子目": x.get("子目"),
                     "定额量": x.get("定额量") or x.get("档"), "基价": x.get("基价"),
                     "合价": x.get("合价"), "人工费": x.get("人工费"), "依据": x.get("说明")})
    if rows:
        _sheet(wb, "措施明细", rows, ["类别", "项目", "子目", "定额量", "基价", "合价", "人工费", "依据"])

    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    wb.save(path)
    return path


# ---------------------------------------------------------------------------
# 造价成果书（江西标准五表，带 source 列）
#
# 与上面的 export() 是**两条并行**的出件路线：export() 给内部看（造价汇总/清单明细/
# 材料价差），export_standard() 给人签字（表-04/08/09/11/13）。后者不改前者一个字节。
#
# 五表都多一列 source，取值来自 provenance 层：computed / copied_from_source。
# 这一列是本任务的全部意义：成果书里「金额对上了」必须能一眼看出是**引擎算的**还是
# **抄源表的**。三条硬约定：
#   1. source 是每表最后一列，列名就是 source；
#   2. 每表最后一行是合计，其 source 写「合计」——下游按 source 过滤数据行时
#      不会把同一笔钱再加一遍（与 provenance.summary() 排除汇总层级同一纪律）；
#   3. 一行里只要混进一笔 copied_from_source，该行就不能标 computed（见 _std_merge）。
#
# 终审补修 1（2026-12-03，source 的第三种取值）：`_std_merge` 原先把不认识的 source
# 过滤掉、剩下空表就返回 computed —— 实测 `_std_merge(["unknown_third_value"])` 得
# `"computed"`。将来 provenance 新增一种来源（estimated / manual / …），成果书就会把它
# **静默标成「引擎算得」**：没人改过那个值，读者拿到的却是错话。现行裁定是**原样透传**
# （见 `_std_merge`），并在表脚补一句「source 出现非 computed/copied_from_source 的取值，
# 请核验数据来源」（`SOURCE_FOOTNOTE`）—— 透传不等于可见，表脚是透传的配套件。
# 取值的定义只从 provenance 导入，本模块不再自带一份字面量。
#
# 终审 fix 1（表-04/09 的假 0.00）：多专业工程没有逐条清单明细时，这两张表原先只写
# 一行「合计 0.00」——而同本成果书表-08 的分部分项是 9,083,195.18，两表直接矛盾，
# 客户翻到表-04 会读成「分部分项为零/漏算」。**「没有明细」不是「金额为零」**，所以
# 明细缺失时金额列一律写 ``NO_AMOUNT``（全表统一用同一个占位符），并加一行说明指向
# 表-08。说明行不带金额，故其 ``source`` 留空（不参与来源统计，也不另造第三个取值）。
#
# 终审 fix 2（表-13 税金丢 depends_on_source）：金额由引擎按税率算出、但计税基数里
# 混进了源表值时，只有 ``source=computed`` 会把它读成「全部由引擎复算」。这类行
# 在 ``含源表依赖`` 列标 True（结构化，可机检），source 列仍只装两个取值。
# ---------------------------------------------------------------------------

#: 江西标准成果书本轮应有的表（一字不改，测试与下游按名取表）。
#: 顺序即 sheet 顺序：表-03 在表-04 之前；表-07 在表-04 之后、表-08 之前；
#: 表-12 在表-11 之后、表-13 之前。
STANDARD_SHEETS = ("表-03单项工程汇总", "表-04分部分项", "表-07人工材料机械汇总",
                   "表-08清单汇总", "表-09综合单价", "表-11措施",
                   "表-12规费税金", "表-13税金")

#: 表-07 的 sheet 名（出件与测试都按这个常量取，避免两处字面量分叉）
SHEET_07 = STANDARD_SHEETS[2]

#: 合计行的 source 取值
TOTAL_ROW = "合计"

def _load_provenance():
    """加载 provenance 模块（兼容包内导入 / tools.engine 导入 / 单文件 spec 加载）。

    source 的取值**只从 provenance 导入**（终审补修问题 1）：取值定义只许有一个事实源。
    本模块原来在这里各写一遍字面量（``COMPUTED = "computed"``），与 provenance 各改
    一次就分叉了 —— 分叉那天，成果书的 source 列就是在说第三种话。
    """
    try:
        from . import provenance as p                    # tools.engine.cost_report
        return p
    except ImportError:
        pass
    try:
        from tools.engine import provenance as p
        return p
    except ImportError:
        pass
    import importlib.util as _iu
    _here = os.path.dirname(os.path.abspath(__file__))
    _sp = _iu.spec_from_file_location("_cr_provenance",
                                      os.path.join(_here, "provenance.py"))
    p = _iu.module_from_spec(_sp)
    _sp.loader.exec_module(p)
    return p


_PROV = _load_provenance()


def _load_resource_summary():
    """加载 resource_summary（表-07 的查询模块）。

    与 `_load_provenance` 同一套三路兼容写法：包内导入 / tools.engine 导入 /
    单文件 spec 加载。查询逻辑（锁册、补价、未计价排除）只在那一处，本模块不复制。
    """
    try:
        from . import resource_summary as m             # tools.engine.cost_report
        return m
    except ImportError:
        pass
    try:
        from tools.engine import resource_summary as m
        return m
    except ImportError:
        pass
    import importlib.util as _iu
    _here = os.path.dirname(os.path.abspath(__file__))
    _sp = _iu.spec_from_file_location("_cr_resource_summary",
                                      os.path.join(_here, "resource_summary.py"))
    m = _iu.module_from_spec(_sp)
    _sp.loader.exec_module(m)
    return m


_RS = _load_resource_summary()

COMPUTED = _PROV.COMPUTED
COPIED = _PROV.COPIED
#: 合法取值的闭集（= provenance.SOURCES），_std_merge 用它判「这算不算未知取值」
SOURCES = tuple(_PROV.SOURCES)

#: 表脚：source 列出现非枚举取值时的核验说明。
#: 透传取值必须配套这一句 —— 只把「estimated」原样写进 20 行里的第 7 行，
#: 没人会逐行比对，所谓「可见」等于「没人看见」。
SOURCE_FOOTNOTE = ("source 出现非 computed/copied_from_source 的取值（%s）："
                   "本表有金额的来源既不是引擎复算、也不是引用源表，"
                   "请核验数据来源后再使用。")

#: 「这个金额没有值」的统一占位符。**不许用 0.00 冒充**：0.00 是「引擎算出来就是零」，
#: 与「本表没有明细/没有取到值」是两件事。全表用同一个符号，读者一眼能分。
NO_AMOUNT = "—"

#: 「金额虽由引擎重算，但计算基数里混进源表值」的列名（表-08/表-13 共用）
DEPENDS_COL = "含源表依赖"


def _std_merge(sources) -> str:
    """一行的 source：全是引擎算得才标 computed，混进源表值降级，未知取值原样透传。

    三种情况分开处理，一种也不许顶替另一种（终审补修问题 1，2026-12-03）：

    1. **没有输入**（空 / None / 空串）→ ``COMPUTED``。这是「未标来源」的既有约定，
       与 `_std_amount` 同一口径：不凭空造一笔污染指控。
    2. **只有两个合法取值** → 全是 computed 才 computed，混进一笔 copied 就 copied。
    3. **出现第三种取值**（``estimated`` / ``manual`` / …）→ **原样透传**：按出现顺序
       去重，多个取值以 ``+`` 连接（如 ``"computed+estimated"``、
       ``"copied_from_source+estimated"``），并在表脚补一句核验说明
       （见 `SOURCE_FOOTNOTE` / `_std_sheet`）。单个未知值就原样返回，不做小写/别名归一。

    第 3 条为什么不能返回 ``COMPUTED``：旧实现先把未知取值过滤掉，剩下空表就返回
    ``computed``。实测::

        _std_merge(["unknown_third_value"])   ->  "computed"     # 旧行为

    后果是将来 provenance 新增一种来源时，成果书会把它**静默标成「引擎算得」**：
    没人改过那个值，读者拿到的却是错话 —— 成果书是签字件，这类「没说谎的错话」
    正是本项目纪律里最忌讳的一类。

    透传而不是抛错：成果书的 source 列本来就是给人看的，原样输出最诚实；而抛错会
    让「只多了个来源标签」把整本成果书卡住，代价大于收益。透传的前提是可见，
    所以配套表脚说明，缺一不可。

    合法取值的定义只在 ``provenance`` 一处（本模块的 COMPUTED/COPIED/SOURCES 由它导入）。
    """
    values = []
    for s in sources or ():
        if s is None:
            continue                          # None 是「没有值」，不是字面量 "None"
        text = str(s).strip()
        if text:
            values.append(text)
    if not values:
        return COMPUTED
    unknown = [v for v in values if v not in SOURCES]
    if unknown:
        # 未知取值原样保留（绝不洗成 computed），已知取值也不丢：一行混了哪几种来源，
        # 就照原样按出现顺序列出来，让表脚那句说明指得出具体是哪些取值。
        return "+".join(dict.fromkeys(values))
    return COMPUTED if all(v == COMPUTED for v in values) else COPIED


def _std_amount(x, *keys) -> dict:
    """取一个字段块的金额 + 来源。

    支持两种写法，因为结果字典里两种都会出现：
    - provenance.mark() 产出 ``{"金额", "source", "note", "depends_on_source"}``
    - 自带字段的行 ``{"合价": ...}`` / ``{"税金": ..., "合计": ...}`` / 裸数值
    取不到值时金额记 0.0（不抛错），但 source 仍按输入取，不因缺值改口径。
    """
    item = {"金额": 0.0, "source": COMPUTED, "note": "", "depends_on_source": False}
    if isinstance(x, dict):
        item["source"] = x.get("source") or COMPUTED
        item["note"] = x.get("note") or ""
        item["depends_on_source"] = bool(x.get("depends_on_source"))
        for k in tuple(keys) + ("金额", "合价", "税金", "合计"):
            if x.get(k) is not None:
                item["金额"] = float(x[k])
                break
        return item
    if x is None:
        return item
    item["金额"] = float(x)
    return item


def _std_depends(result: dict) -> bool:
    """项目级「含源表依赖」：金额由引擎重算，但计算基数里混进了源表值。

    取数顺序（先说清用的是哪一层，别让读者猜）：

    1. ``result["provenance"]``——fee_engine 在算的时候打的标记，**唯一权威**；
    2. 顶层金额块自带的 ``depends_on_source``（`provenance.mark()` 的产出形态）；
    3. 都没有时才看 ``措施费覆盖``：源表覆盖一旦用了，下游必然含源表值。

    三条都取不到就返回 False——不替调用方猜「这大概算个依赖」，
    凭空造一笔污染指控和凭空洗白一样坏。
    """
    prov = result.get("provenance")
    if isinstance(prov, dict) and prov:
        for key in ("税前工程造价", "税金", "费用合计"):
            block = prov.get(key)
            if isinstance(block, dict) and block.get("depends_on_source"):
                return True
        return False
    for key in ("税前造价", "税前工程造价", "税金", "工程总造价", "费用合计"):
        block = result.get(key)
        if isinstance(block, dict) and block.get("depends_on_source"):
            return True
    return result.get("措施费覆盖") is not None


def _std_bills(result: dict) -> list[dict]:
    """清单项（表-04 / 表-09 共用）。一行一个清单项，不展开人材机明细。"""
    raw = None
    for key in ("清单明细", "分部分项明细", "分部分项"):
        if isinstance(result.get(key), list):
            raw = result[key]
            break
    rows = []
    for i, x in enumerate(raw or [], 1):
        x = x if isinstance(x, dict) else {"合价": x}
        code = str(x.get("清单编码") or "").strip()
        name = str(x.get("清单名称") or x.get("名称") or x.get("清单") or "").strip()
        if not code and name[:1].isdigit():
            head, _, tail = name.partition(" ")
            if head.isdigit() and len(head) >= 9:
                code, name = head, tail or ""
        qty = x.get("工程量")
        price = x.get("综合单价")
        amount = x.get("合价")
        if amount is None and qty is not None and price is not None:
            amount = float(qty) * float(price)          # 合价与量价自洽，不手填
        rows.append({
            "序号": i, "清单编码": code, "清单名称": name,
            "项目特征": x.get("项目特征") or "", "单位": x.get("单位") or "",
            "工程量": "" if qty is None else float(qty),
            "综合单价": "" if price is None else round(float(price), 2),
            "合价": round(float(amount or 0), 2),
            "source": x.get("source") or COMPUTED,
        })
    return rows


def _std_measures(result: dict) -> list[dict]:
    """措施项。优先读 ``措施项目``；否则从既有 ``措施一明细``/``措施二明细`` 取；
    多专业（compute_multi）结果没有措施明细，就按专业取 ``总价措施费`` 分行。"""
    raw = result.get("措施项目")
    explicit = isinstance(raw, list)
    if not explicit:
        raw = []
        for x in (result.get("措施一明细") or {}).get("措施项目") or []:
            raw.append({"名称": x.get("名称"), "子目": x.get("子目"),
                        "单位": x.get("单位"), "合价": x.get("合价"),
                        "依据": x.get("依据"), "source": x.get("source")})
        for x in (result.get("措施二明细") or {}).get("措施二") or []:
            raw.append({"名称": x.get("项"), "单位": x.get("单位"),
                        "合价": x.get("合价"), "依据": x.get("说明"),
                        "source": x.get("source")})
        if not raw:
            for u in result.get("分专业") or []:
                if isinstance(u, dict) and u.get("总价措施费") is not None:
                    raw.append({
                        "名称": "总价措施费－%s" % (u.get("单位工程") or u.get("专业") or ""),
                        "单位": "项", "工程量": 1.0,
                        "计算基础": "分部分项工程费",
                        "合价": u.get("总价措施费"),
                        "依据": "各专业按费率取费"})
    rows = []
    for i, x in enumerate(raw, 1):
        x = x if isinstance(x, dict) else {"合价": x}
        name = (x.get("名称") or x.get("项") or x.get("项目") or
                x.get("子目") or "")
        rate = x.get("费率%")
        rows.append({
            "序号": i, "项目名称": str(name),
            "单位": x.get("单位") or "",
            "工程量": "" if x.get("工程量") is None else float(x["工程量"]),
            "计算基础": x.get("计算基础") or "",
            "费率%": "" if rate is None else float(rate),
            "合价": round(float(x.get("合价") or 0), 2),
            "依据": x.get("依据") or x.get("说明") or "",
            "source": x.get("source") or COMPUTED,
        })
    # 明细没覆盖到「总价措施（组织措施）」/「措施费覆盖」时补一行差额：
    # full_cost 的明细只列单价措施（组织措施只给合计），compute_multi 连明细都没有。
    # 宁可显式列一行残差，也不让表-11 的合计与措施项目合计对不上。
    #
    # 评审 I2：调用方给了 `措施项目` 列表**不等于**它是完整的——必须拿它自己的
    # 加总与 `措施项目合计` 比，差在容差内才不补残差行；否则照样补。
    authoritative = result.get("措施项目合计")
    if authoritative is None and not explicit:
        authoritative = result.get("总价措施费")
    if authoritative is not None:
        detail_sum = round(sum(float(r["合价"]) for r in rows), 2)
        residual = round(float(authoritative) - detail_sum, 2)
        if abs(residual) > 0.02:
            if explicit:
                name = "措施明细未覆盖的差额（未展开明细）"
            elif result.get("措施费覆盖") is not None:
                name = "措施费覆盖差额（源表值替换引擎算得）"
            else:
                name = "总价措施费（组织措施，未展开明细）"
            # M2：这是减法残差，不是独立复算 —— 不许标 computed 冒充引擎算得。
            rows.append({
                "序号": len(rows) + 1, "项目名称": name,
                "单位": "项", "工程量": 1.0, "计算基础": "分部分项工程费",
                "费率%": "", "合价": residual,
                "依据": "措施项目合计 {:,.2f} − 明细合计 {:,.2f}（减法残差，非独立复算）"
                        .format(float(authoritative), detail_sum),
                "source": COPIED,
            })
    return rows


def _std_tax_rows(result: dict) -> list[dict]:
    """税金一行：计税基数 / 税率 / 税金 / 合计。合计由基数+税金推出，不手填。

    每行另带 ``含源表依赖``（终审 fix 2）：税金的金额确实是引擎按税率算的，但计税
    基数里混进源表覆盖值时，只看 ``source=computed`` 会把这张表读成「税金全部由
    引擎独立复算」。依赖与否单列一列，source 列仍只装 computed / copied_from_source。
    """
    tax = result.get("税金")
    pre = _std_amount(result.get("税前造价") if result.get("税前造价") is not None
                      else result.get("税前工程造价"))
    # 项目级依赖：计税基数 = 税前工程造价，税前含源表值时税金必然跟着含
    proj_dep = _std_depends(result)
    if isinstance(tax, dict):
        base = tax.get("计税基数")
        base = pre["金额"] if base is None else float(base)
        rate = tax.get("税率%")
        if rate is None:
            rate = tax.get("税率")
        amount = tax.get("税金")
        amount = tax.get("金额") if amount is None else amount
        amount = 0.0 if amount is None else float(amount)
        total = tax.get("合计")
        total = base + amount if total is None else float(total)
        depends = bool(tax.get("depends_on_source")) or pre["depends_on_source"] or proj_dep
        return [{"序号": 1,
                 "计税依据": tax.get("计税依据") or "税前工程造价",
                 "计税基数": round(base, 2),
                 "税率%": 0.0 if rate is None else float(rate),
                 "税金": round(amount, 2),
                 "合计": round(total, 2),
                 "备注": tax.get("note") or "",
                 DEPENDS_COL: depends,
                 "source": tax.get("source") or COMPUTED}]
    if tax is None:
        return []
    rate = result.get("税率%")
    if rate is None:
        rate = result.get("税率")
    amount = float(tax)
    depends = pre["depends_on_source"] or proj_dep
    return [{"序号": 1, "计税依据": "税前工程造价",
             "计税基数": round(pre["金额"], 2),
             "税率%": 0.0 if rate is None else float(rate),
             "税金": round(amount, 2), "合计": round(pre["金额"] + amount, 2),
             "备注": "", DEPENDS_COL: depends, "source": COMPUTED}]


#: 分专业税金表脚：分摊口径必须写在表上，否则这组数字会被读成「各专业独立计税」
TAX_ALLOC_NOTE = ("分专业税金按税前工程造价占比分摊，非各专业独立计税；"
                  "分专业合计仅供分析，以项目级合计为准。"
                  "分摊税率＝分摊税金÷该专业税前工程造价{rate}。")


def _std_allocate_tax(result: dict, rows: list[dict]) -> str:
    """把项目级税金按各专业税前占比分摊到 ``行类型 == "unit"`` 的专业行。

    口径（brief 给定，不许自创）::

        某专业税金 = 项目级税金 × (该专业税前 / 各专业税前之和)

    两条硬规矩：

    1. **Σ专业税金 == 项目级税金**（容差 0.02）。逐行按 0.01 四舍五入会留尾差，
       尾差不用 float 自己凑：用 Decimal 记下「项目级税金 − Σ已分摊」，整笔加到
       **最后一个有税前造价的专业**，并在该行「备注」写「分摊尾差调整」。
       尾差超过容差说明分摊口径不成立（项目级税金不是按这批税前算的），
       此时整表留空、返回 ""——宁可不写，也不出一张自己都对不上的表。
    2. 分摊结果**不许看起来像独立计税**：返回表脚文本（含分摊税率口径），
       由 ``_std_sheet`` 写在合计行之后。
    3. 专业行本身已有税金/合计（调用方独立计税的结果）时整表不分摊、原样保留。

    返回表脚文本；未分摊（无税金 / 无税前 / 已有专业级税 / 尾差超容差）时返回 ""。
    """
    from decimal import Decimal, ROUND_HALF_UP

    tax_in = result.get("税金")
    if tax_in is None:
        return ""
    tax = Decimal(str(round(float(_std_amount(tax_in, "税金")["金额"]), 2)))
    units = [r for r in rows if r.get("行类型") == "unit"]
    # 专业行本来就有税金（调用方自己的独立计税结果）时**不许分摊**：既不能覆盖真实
    # 数据，也不能只补一半留一半——两种做法都会让「哪些是分摊、哪些是自算」分不清。
    if any(r.get("税金") not in (None, "") or r.get("合计") not in (None, "")
           for r in units):
        return ""
    weights = []
    for r in units:
        pre = Decimal(str(round(float(r.get("税前工程造价") or 0), 2)))
        if pre > 0:
            weights.append((r, pre))
    if not weights:
        return ""
    total_pre = sum(w for _, w in weights)
    quota = Decimal("0.01")
    shares = [(r, (tax * w / total_pre).quantize(quota, rounding=ROUND_HALF_UP))
              for r, w in weights]
    delta = tax - sum(s for _, s in shares)
    if abs(delta) > Decimal("0.02"):
        return ""
    # 尾差整笔加在最后一个有税前造价的专业：不摊给税前为 0 的行，也不靠浮点数凑
    last_row, last_share = shares[-1]
    shares[-1] = (last_row, last_share + delta)
    for r, s in shares:
        pre = Decimal(str(round(float(r["税前工程造价"]), 2)))
        r["税金"] = float(s)
        r["合计"] = float((pre + s).quantize(quota, rounding=ROUND_HALF_UP))
        # 分摊税率＝分摊税金÷该专业税前：分母是各专业税前之和，故略低于项目级税率
        r["分摊税率%"] = float((s * 100 / pre).quantize(quota, rounding=ROUND_HALF_UP))
        r["备注"] = ""
    if delta:
        last_row["备注"] = "分摊尾差调整"
    rate = result.get("税率")
    if rate is None:
        rate = result.get("税率%")
    hit = "" if rate is None else "（项目级税率 %s%%）" % format(float(rate), "g")
    return TAX_ALLOC_NOTE.format(rate=hit)


def _std_summary_rows(result: dict, bills: list[dict], measures: list[dict],
                      *, allocate_tax: bool = True) -> tuple[list[dict], list[str]]:
    """表-08 清单汇总：有分专业就一专业一行，否则整册一行。

    分列口径（**必须能加出税前工程造价**，否则这张表就是假的）：

        分部分项 + 材料价差 + 管理费与利润 + 措施项目 + 其他项目 + 规费
        + 未归属差额 = 税前工程造价

    ``管理费与利润`` 单列：full_cost 把管理费/利润放在顶层（清单合价里不含），
    折进「分部分项」会让人误以为清单综合单价含管理费利润。``未归属差额`` 是本表
    没建模的费用项的显式残差（正常为 0.00），不藏在任何一列里。

    ``allocate_tax=True``（默认）时，分专业行的 税金/合计 由 ``_std_allocate_tax``
    按税前造价占比分摊项目级税金；返回 ``(rows, 表脚文本列表)``。关闭时与旧行为
    一字不差（分专业行留空），只返回 ``(rows, [])``。
    """
    units = result.get("分专业")
    if isinstance(units, list) and units:
        includes_manage = bool(result.get("分部分项含管理利润"))
        rows = []
        for i, p in enumerate(units, 1):
            fx_u = round(float(p.get("分部分项") or 0), 2)
            diff_u = round(float(p.get("材料价差") or 0), 2)
            # 分部分项已是「综合单价合价」（含管理费+利润）时不得再加一次
            fee_u = 0.0 if includes_manage else round(
                float(p.get("企业管理费") or p.get("管理费") or 0) +
                float(p.get("利润") or 0), 2)
            cs_u = round(float(p.get("措施项目") or p.get("措施项目合计") or
                               p.get("总价措施费") or p.get("措施费") or 0), 2)
            other_u = round(float(p.get("其他项目") or 0), 2)
            guifei_u = round(float(p.get("规费") or 0), 2)
            parts_u = round(fx_u + diff_u + fee_u + cs_u + other_u + guifei_u, 2)
            pre_u = round(float(p.get("税前工程造价") or p.get("税前") or 0), 2)
            pre_u = pre_u or parts_u
            # 评审 I1：残差按该专业自己的各项加总与税前比，不许硬写 0.0。
            # 硬写 0 会把「这一行自己都加不平」藏起来，是反方向的藏数。
            gap_u = round(pre_u - parts_u, 2)
            if abs(gap_u) <= 0.02:
                gap_u = 0.0
            tax_u = p.get("税金")
            total_u = p.get("合计")
            if total_u is None:
                total_u = p.get("工程总造价")
            rows.append({
                "序号": i,
                "单位工程": p.get("单位工程") or p.get("专业") or "",
                "清单项数": p.get("清单项数") or "",
                "分部分项": fx_u,
                "材料价差": diff_u,
                "管理费与利润": fee_u,
                "措施项目": cs_u,
                "其他项目": other_u,
                "规费": guifei_u,
                "未归属差额": gap_u,
                "税前工程造价": pre_u,
                # 税金按项目汇总计，专业级没有就留空 —— 不拿 0 冒充「这个专业没税」
                "税金": "" if tax_u is None else round(float(tax_u), 2),
                "合计": "" if total_u is None else round(float(total_u), 2),
                # 专业级：该专业自己有没有混进源表值，由分专业行自己说（不替它猜）
                DEPENDS_COL: bool(p.get("depends_on_source")),
                "source": p.get("source") or COMPUTED,
                "行类型": "unit",
            })

        # 「逐行相加」这件事必须摆在表上：上一轮只保证了每行内部自平，
        # 跨行汇总不平（合盛路差 18,708.75）却在表上无处可见 —— 换个位置的假平衡。
        allocated = _std_allocate_tax(result, rows) if allocate_tax else ""
        subtotal_parts = {k: round(sum(float(r.get(k) or 0) for r in rows), 2)
                          for k in _SUMMARY_PARTS}
        subtotal_pre = round(sum(float(r["税前工程造价"]) for r in rows), 2)
        sub_gap = round(subtotal_pre - sum(subtotal_parts[k] for k in _SUMMARY_PARTS), 2)
        rows.append({
            "序号": len(rows) + 1, "单位工程": "分专业明细合计（逐行相加）",
            "清单项数": sum(int(r["清单项数"] or 0) for r in rows) or "",
            "分部分项": subtotal_parts["分部分项"],
            "材料价差": subtotal_parts["材料价差"],
            "管理费与利润": subtotal_parts["管理费与利润"],
            "措施项目": subtotal_parts["措施项目"],
            "其他项目": subtotal_parts["其他项目"],
            "规费": subtotal_parts["规费"],
            "未归属差额": 0.0 if abs(sub_gap) <= 0.02 else sub_gap,
            "税前工程造价": subtotal_pre,
            # 小计行是「逐行相加」，专业行分摊了多少税金，这里就跟着加多少
            "税金": "" if not allocated else round(
                sum(float(r.get("税金") or 0) for r in rows), 2),
            "合计": "" if not allocated else round(
                sum(float(r.get("合计") or 0) for r in rows), 2),
            DEPENDS_COL: any(bool(r.get(DEPENDS_COL)) for r in rows),
            "source": _std_merge([r["source"] for r in rows]),
            "行类型": "subtotal",
        })

        # 项目级合计与小计不等时，差额自成一「调整」行并写清来源：
        # 数字能追、能对账，不摊进「措施项目」列、也不改分专业行的引擎值。
        proj_pre = result.get("税前工程造价")
        if proj_pre is None:
            proj_pre = result.get("税前造价")
        if proj_pre is not None:
            proj_pre = round(float(proj_pre), 2)
            adj = round(proj_pre - subtotal_pre, 2)
            if abs(adj) > 0.02:
                override = result.get("措施费覆盖")
                engine_cs = subtotal_parts["措施项目"]
                if override is not None and abs(adj - (float(override) - engine_cs)) <= 0.02:
                    label = ("措施费源表覆盖调整（源表 {:,.2f} − 引擎算得 {:,.2f}）"
                             .format(float(override), engine_cs))
                    measure_col, residual = adj, 0.0
                else:
                    label = "项目级合计与分专业明细合计之差（原因未在专业行体现）"
                    measure_col, residual = 0.0, adj
                rows.append({
                    "序号": len(rows) + 1, "单位工程": label, "清单项数": "",
                    "分部分项": 0.0, "材料价差": 0.0, "管理费与利润": 0.0,
                    "措施项目": measure_col, "其他项目": 0.0, "规费": 0.0,
                    "未归属差额": residual, "税前工程造价": adj,
                    # 调整只作用于税前（项目级税金不随覆盖变），税金列写「不适用」，
                    # 合计列与税前列同值——否则读者无法从小计+调整对出项目级合计。
                    "税金": NO_AMOUNT, "合计": adj,
                    # 调整行本身就是「用源表覆盖值凑出来的」，必然含源表依赖
                    DEPENDS_COL: True,
                    "source": COPIED,
                    "行类型": "adjust",
                })
        return rows, ([allocated] if allocated else [])

    fx = _std_amount(result.get("分部分项"))
    fx_amount = fx["金额"] or round(sum(float(r["合价"]) for r in bills), 2)
    diff = _std_amount(result.get("材料价差合计"), "材料价差合计")
    # compute_multi 的 分部分项 已是「综合单价合价」（含管理费+利润），再加就重复
    fee_mp = 0.0 if result.get("分部分项含管理利润") else round(
        float(_std_amount(result.get("管理费"))["金额"] +
              _std_amount(result.get("利润"))["金额"]), 2)
    cs_authoritative = result.get("措施项目合计")
    cs = round(sum(float(r["合价"]) for r in measures), 2)
    if cs_authoritative is not None:
        cs = round(float(cs_authoritative), 2)
    other = _std_amount(result.get("其他项目"))
    guifei = _std_amount(result.get("规费"))
    pre = _std_amount(result.get("税前造价") if result.get("税前造价") is not None
                      else result.get("税前工程造价"))
    parts = round(fx_amount + diff["金额"] + fee_mp + cs + other["金额"] +
                  guifei["金额"], 2)
    pre_amount = pre["金额"] or parts
    residual = round(pre_amount - parts, 2)          # 本表未建模的费用项，显式列残差
    if abs(residual) <= 0.02:
        residual = 0.0
    tax = _std_amount(result.get("税金"), "税金")
    tot = _std_amount(result.get("工程总造价"), "合计")
    total_amount = tot["金额"] or round(pre_amount + tax["金额"], 2)
    sources = ([r["source"] for r in bills] + [r["source"] for r in measures] +
               [fx["source"], diff["source"], other["source"], guifei["source"],
                pre["source"], tax["source"]])
    return [{
        "序号": 1,
        "单位工程": result.get("工程名称") or "本工程",
        "清单项数": len(bills),
        "分部分项": round(fx_amount, 2),
        "材料价差": round(diff["金额"], 2),
        "管理费与利润": fee_mp,
        "措施项目": cs,
        "其他项目": round(other["金额"], 2),
        "规费": round(guifei["金额"], 2),
        "未归属差额": residual,
        "税前工程造价": round(pre_amount, 2),
        "税金": round(tax["金额"], 2),
        "合计": round(total_amount, 2),
        # 整册一行：任一计入金额的块被标了 depends_on_source，这一行就含源表依赖
        DEPENDS_COL: bool(pre["depends_on_source"] or tax["depends_on_source"] or
                          tot["depends_on_source"] or _std_depends(result)),
        "source": _std_merge(sources),
    }], []


#: 表-08 各列中参与「加出税前工程造价」的分项列
_SUMMARY_PARTS = ("分部分项", "材料价差", "管理费与利润", "措施项目",
                  "其他项目", "规费")


def _std_summary_total(result: dict, rows: list[dict]) -> dict:
    """表-08 合计行：多专业时取**项目级权威值**，不是把各专业行相加。

    为什么不能相加：合盛路（措施费覆盖 115,821.65）里三个专业的税前之和是
    9,435,116.90，而项目税前是 9,416,408.15 —— 差的 18,708.75 正是那个覆盖差额，
    它发生在项目级、不落在任何单专业上。合计行照抄相加会把 18,708.75 摊没，
    表-08 与表-13 就对不上。残差同样显式列在「未归属差额」列。

    只统计 ``行类型 == "unit"`` 的行：小计行与调整行是同一笔钱的另一种说法，
    一起加会把 18,708.75 数两遍（与 provenance.summary() 排除汇总层级同一纪律）。
    """
    rows = [r for r in rows if r.get("行类型", "unit") == "unit"]
    total = {k: round(sum(float(r.get(k) or 0) for r in rows), 2)
             for k in _SUMMARY_PARTS}
    total["单位工程"] = "项目级合计"
    if result.get("总价措施费") is not None:
        total["措施项目"] = round(float(result["总价措施费"]), 2)
    if result.get("规费") is not None:
        total["规费"] = round(float(result["规费"]), 2)
    if result.get("其他项目") is not None:
        total["其他项目"] = round(float(result["其他项目"]), 2)
    if result.get("材料价差合计") is not None:
        total["材料价差"] = round(float(result["材料价差合计"]), 2)
    pre = result.get("税前工程造价") if result.get("税前工程造价") is not None \
        else result.get("税前造价")
    parts = round(sum(total[k] for k in _SUMMARY_PARTS), 2)
    pre = parts if pre is None else round(float(pre), 2)
    total["税前工程造价"] = pre
    gap = round(pre - parts, 2)
    total["未归属差额"] = 0.0 if abs(gap) <= 0.02 else gap
    if result.get("税金") is not None:
        total["税金"] = round(float(_std_amount(result.get("税金"), "税金")["金额"]), 2)
    grand = result.get("费用合计")
    if grand is None:
        grand = result.get("工程总造价")
    if grand is not None:
        total["合计"] = round(float(grand), 2)
    total[DEPENDS_COL] = _std_depends(result)
    return total


#: 表-03 表脚：与表-08 的关系必须写在表上（两表是同一批数据的两个视角）
TABLE03_NOTE = ("本表与表-08清单汇总同源：表-03 按单位工程视角、表-08 按费用构成视角列示"
                "同一批数据，两表项目级合计均为 {grand}；表-08 另有材料价差、管理费与利润、"
                "未归属差额分列。{extra}")

#: 表-12 表脚：税金段与表-13 的关系
TABLE12_NOTE = ("本表税金段与表-13税金同源：计税基数、税率、税金、合计为同一组数（同一计税"
                "口径）；表-13 另列「含源表依赖」与备注，本表不重复列示。")

#: 表-12 计税扣除行的行名（扣了专业工程暂估价时单列，不混进计税基数）
TABLE12_DEDUCT_LABEL = "计税扣除（专业工程暂估价）"
#: 表-12 计税基数行的行名
TABLE12_BASE_LABEL = "计税基数（税前工程造价 − 计税扣除）"


def _money_text(x) -> str:
    """金额文本：千分位、两位小数。取不到值（None / NO_AMOUNT）原样写占位符。"""
    if x is None or x == NO_AMOUNT:
        return NO_AMOUNT
    return format(round(float(x), 2), ",.2f")


def _std_project_grand(result: dict):
    """项目级总造价（数值或 None）。``费用合计`` 优先，退到 ``工程总造价``。"""
    block = result.get("费用合计")
    if block is None:
        block = result.get("工程总造价")
    if block is None:
        return None
    return round(float(_std_amount(block, "合计")["金额"]), 2)


def _std_project_pre(result: dict):
    """项目级税前工程造价（数值或 None）。"""
    block = result.get("税前造价")
    if block is None:
        block = result.get("税前工程造价")
    if block is None:
        return None
    return round(float(_std_amount(block)["金额"]), 2)


def _std_project_tax(result: dict):
    """项目级税金（数值或 None）。``税金`` 既可能是金额块也可能是裸数值。"""
    block = result.get("税金")
    if block is None:
        return None
    return round(float(_std_amount(block, "税金")["金额"]), 2)


def _std_unit_other(p: dict, includes_manage: bool, has_deduction: bool):
    """单位工程的「其他项目」与「未归属差额」两列（`(other, gap)`）。

    ``compute_multi`` 的分专业行不带 ``其他项目``：它已被折进该专业的税前工程造价。
    只有在下面这条恒等式成立时，才能把残差读成其他项目费::

        税前工程造价 = 分部分项 + 措施项目 + 其他项目 + 规费

    - 分部分项是「综合单价合价」（含管理费+利润）且**没有**计税扣除 → 残差即其他项目；
    - 否则（定额计价，或扣了专业工程暂估价：单位工程税前已扣掉项目级暂估）残差里
      混着别的东西，分不开 —— 两列都写 ``NO_AMOUNT``，不拿残差冒充其他项目。
    """
    fx = float(p.get("分部分项") or 0)
    cs = float(p.get("措施项目") or p.get("措施项目合计") or
               p.get("总价措施费") or p.get("措施费") or 0)
    gf = float(p.get("规费") or 0)
    pre = float(p.get("税前工程造价") or 0)
    if p.get("其他项目") is not None:
        other = round(float(p["其他项目"]), 2)
        gap = round(pre - (fx + cs + other + gf), 2)
        return other, (0.0 if abs(gap) <= 0.02 else gap)
    if includes_manage and not has_deduction:
        return round(pre - (fx + cs + gf), 2), 0.0
    return NO_AMOUNT, NO_AMOUNT


def _std_table03_rows(result: dict, bills: list[dict], measures: list[dict],
                      *, allocate_tax: bool = True):
    """表-03 单项工程汇总：一行一个单位工程 + 跨专业差额行。

    口径与表-08 共用同一批取数函数与同一个税金分摊函数（`_std_allocate_tax`）：
    两张表是同一批数据的两个视角，任何一个数换算法都会让两表对不上。

    返回 ``(rows, notes, amounts, total)``：
    - ``amounts``：可求和的金额列（NO_AMOUNT 列在 `_std_sheet` 里不求和）；
    - ``total``：合计行覆盖值（税金/合计取项目级权威值，不由逐行相加凑）。
    """
    units = result.get("分专业")
    grand = _std_project_grand(result)
    project_tax = _std_project_tax(result)
    rows: list[dict] = []
    notes: list[str] = []

    if isinstance(units, list) and units:
        includes_manage = bool(result.get("分部分项含管理利润"))
        has_deduction = bool(result.get("计税扣除"))
        for i, p in enumerate(units, 1):
            pre = p.get("税前工程造价")
            pre = round(float(pre), 2) if pre is not None else 0.0
            other, gap = _std_unit_other(p, includes_manage, has_deduction)
            rows.append({
                "序号": i,
                "单位工程": p.get("单位工程") or p.get("专业") or "",
                "分部分项": round(float(p.get("分部分项") or 0), 2),
                "措施项目": round(float(p.get("措施项目") or p.get("措施项目合计") or
                                       p.get("总价措施费") or p.get("措施费") or 0), 2),
                "其他项目": other,
                "规费": round(float(p.get("规费") or 0), 2),
                "未归属差额": gap,
                # 单位工程级税金/合计：调用方自己算过就留着，没有就交给分摊
                "税金": p.get("税金"),
                "合计": p.get("合计") if p.get("合计") is not None
                        else p.get("工程总造价"),
                "税前工程造价": pre,          # 分摊用，不写进表（不在列里）
                "行类型": "unit",
                "source": p.get("source") or COMPUTED,
            })

        pre_sum = round(sum(float(r["税前工程造价"]) for r in rows), 2)
        proj_pre = _std_project_pre(result)
        if proj_pre is not None:
            adj = round(proj_pre - pre_sum, 2)
            if abs(adj) > 0.02:
                override = result.get("措施费覆盖")
                engine_cs = round(sum(float(r["措施项目"]) for r in rows
                                      if isinstance(r["措施项目"], (int, float))), 2)
                if override is not None and abs(adj - (float(override) - engine_cs)) <= 0.02:
                    label = ("措施费源表覆盖调整（源表 {} − 引擎算得 {}）"
                             .format(_money_text(override), _money_text(engine_cs)))
                    measure_col, gap_col = adj, 0.0
                else:
                    label = "项目级合计与单位工程合计之差（原因未在单位工程行体现）"
                    measure_col, gap_col = 0.0, adj
                rows.append({
                    "序号": len(rows) + 1, "单位工程": label,
                    "分部分项": 0.0, "措施项目": measure_col,
                    "其他项目": 0.0, "规费": 0.0, "未归属差额": gap_col,
                    # 调整行只作用在税前：项目级税金不随覆盖变，税金列写「不适用」
                    "税金": NO_AMOUNT, "合计": adj,
                    "税前工程造价": 0.0, "行类型": "adjust",
                    "source": COPIED,
                })

        allocated = _std_allocate_tax(result, rows) if allocate_tax else ""
        for r in rows:
            if r.get("行类型") == "unit":
                if r.get("税金") is None:
                    r["税金"] = NO_AMOUNT       # 分摊不掉 → 占位符，不写 0.00
                if r.get("合计") is None:
                    r["合计"] = NO_AMOUNT
    else:
        # 单专业：退化为一行（金额口径与表-08 整册一行一致）
        fx = _std_amount(result.get("分部分项"))
        fx_amount = fx["金额"] or round(
            sum(float(r["合价"]) for r in bills), 2)
        cs = result.get("措施项目合计")
        cs_amount = (round(float(cs), 2) if cs is not None
                     else round(sum(float(r["合价"]) for r in measures), 2))
        other = _std_amount(result.get("其他项目"))
        guifei = _std_amount(result.get("规费"))
        pre = _std_amount(result.get("税前造价") if result.get("税前造价") is not None
                          else result.get("税前工程造价"))
        pre_amount = pre["金额"] or round(
            fx_amount + cs_amount + other["金额"] + guifei["金额"], 2)
        total_amount = grand if grand is not None else (
            round(pre_amount + project_tax, 2) if project_tax is not None else None)
        # 整册一行也要自己加得平：不平的残差单列在「未归属差额」，不藏进任何一列
        gap = round(pre_amount - (fx_amount + cs_amount + other["金额"] +
                                  guifei["金额"]), 2)
        rows.append({
            "序号": 1,
            "单位工程": result.get("工程名称") or "本工程",
            "分部分项": round(fx_amount, 2),
            "措施项目": cs_amount,
            "其他项目": round(other["金额"], 2),
            "规费": round(guifei["金额"], 2),
            "未归属差额": 0.0 if abs(gap) <= 0.02 else gap,
            "税金": project_tax if project_tax is not None else NO_AMOUNT,
            "合计": total_amount if total_amount is not None else NO_AMOUNT,
            "税前工程造价": round(pre_amount, 2),
            "行类型": "unit",
            "source": _std_merge([r["source"] for r in bills] +
                                 [r["source"] for r in measures] +
                                 [fx["source"], other["source"], guifei["source"],
                                  pre["source"]]),
        })
        allocated = ""

    amounts = ("分部分项", "措施项目", "其他项目", "规费", "未归属差额",
               "税金", "合计")
    has_row_total = any(isinstance(r.get("合计"), (int, float)) for r in rows)
    rows_sum = round(sum(float(r["合计"]) for r in rows
                         if isinstance(r.get("合计"), (int, float))), 2)
    extra = ""
    if grand is None:
        extra = "项目级总造价未取到，本表合计只到单位工程行。"
    elif abs(round(grand - rows_sum, 2)) > 0.02:
        extra = ("本表各行合计之和 {} 与项目级合计相差 {}，差额原因未在行内取到，"
                 "请核验。").format(_money_text(rows_sum),
                                    _money_text(round(grand - rows_sum, 2)))
    notes.append(TABLE03_NOTE.format(
        grand=_money_text(grand), extra=extra))
    if allocated:
        notes.append(allocated)
    if any(r.get("其他项目") == NO_AMOUNT for r in rows):
        notes.append("本工程存在无法按单位工程分离的费用（分部分项未含管理费与利润，"
                     "或计税时扣除了专业工程暂估价），「其他项目」「未归属差额」两列"
                     "记「—」，不作拆分，项目级金额见表-08。")
    tax_sum = round(sum(float(r["税金"]) for r in rows
                        if isinstance(r.get("税金"), (int, float))), 2)
    has_row_tax = any(isinstance(r.get("税金"), (int, float)) for r in rows)
    total_grand = grand if grand is not None else (rows_sum if has_row_total else None)
    total_tax = project_tax if project_tax is not None else (
        tax_sum if has_row_tax else None)
    total = {"单位工程": "项目级合计",
             "税金": total_tax if total_tax is not None else NO_AMOUNT,
             "合计": total_grand if total_grand is not None else NO_AMOUNT}
    return rows, notes, amounts, total


#: 表-07 列头。``规格型号`` 保留（江西成果书体例），但消耗量库无此字段，
#: 一律留空并在表脚说明 —— 留空是「库里没有」，编一个是「骗人」。
RS07_COLS = ("序号", "类别", "名称", "规格型号", "单位", "数量", "单价", "合价",
             "备注", "source")

#: 表-07 没有定额编号时的说明（与表-04/09 的 NO_AMOUNT 同一纪律：不给空表、不给假数）
TABLE07_NO_BILL = ("无清单明细，无法汇总：本结果只有金额、没有逐条定额编号与定额量，"
                   "人材机无法展开（分部分项金额见表-04/表-08）。")

#: 表-07 表脚：与表-04/表-08 的关系（人材机是直接费，分部分项含管理费与利润）
TABLE07_NOTE = ("本表为定额人材机合计（直接费口径）：数量 = Σ(定额量×消耗量)、"
                "合价 = Σ(数量×单价)，单价取消耗量库定额单价，不含企业管理费与利润。"
                "与表-04分部分项 {fx} 元相比差 {diff} 元（占分部分项 {ratio}）；"
                "两表**不要求相等**——{why}")

#: 差额在舍入范围内时的解释（分部分项本身不含管理费利润的情形）
TABLE07_WHY_ROUND = ("本工程差额在逐笔舍入范围内：分部分项即 Σ(基价×定额量)，"
                     "管理费与利润在表-08「管理费与利润」列单列，未折进分部分项。")
#: 差额超出舍入范围时的解释（compute_multi 口径：分部分项含管理费利润）
TABLE07_WHY_FEE = ("差额是综合单价里人材机以外的费用（管理费与利润、材料价差等），"
                   "本表只到直接费。")


def _std_table07_rows(result: dict, *, db: str | None = None):
    """表-07 人工材料机械汇总：按类别分段 + 段小计 + 全表总计。

    数据全部来自 ``resource_summary.summarize``（本函数只排版，不改数）：

    - 有清单明细（含定额编号）→ 逐条人材机：人工段 / 材料段 / 机械段，
      段内按合价降序，每段小计，最后总计；
    - 无定额编号 → 一行说明 + 一行合计（金额写 ``NO_AMOUNT``）。「无法汇总」与
      「合计为零」必须一眼分得开，多专业汇总结果正是这一支。

    返回 ``(rows, notes, total)``；``total`` 覆盖合计行（``own_total=True`` 时本表
    自带小计/总计行，`_std_sheet` 不再自动追加合计）。
    """
    bills = result.get("清单明细")
    bills = bills if isinstance(bills, list) else []
    got = _RS.summarize(bills, db=db or _RS.default_db(),
                        tax_mode=str(result.get("计税方式") or result.get("计税")
                                     or "一般计税"))
    items = got["items"]
    stats = got["stats"]

    if not items:
        reason = TABLE07_NO_BILL
        if stats.get("子目数"):
            reason = ("无清单明细，无法汇总：清单明细里有 {n} 条记录，但一条都没有"
                      "可用的定额编号与定额量。").format(n=stats["子目数"])
        if not stats.get("库存在", True):
            reason = ("无法汇总：消耗量库不存在（{db}），人材机无从展开。"
                      .format(db=stats.get("库")))
        note = {c: "" for c in RS07_COLS}
        # 说明行按全本通行的表脚写法（首列「注」、source 留空）：它既不是数据行，
        # 也不是合计行，下游按 source 过滤数据行时不会把它当钱。
        note["序号"] = "注"
        note["名称"] = reason
        grand = {c: "" for c in RS07_COLS}
        grand.update({"序号": TOTAL_ROW, "类别": "总计",
                      "名称": "人工＋材料＋机械 合计",
                      "数量": NO_AMOUNT, "单价": NO_AMOUNT, "合价": NO_AMOUNT,
                      "source": TOTAL_ROW})
        notes = []
        miss = stats.get("未命中") or []
        if miss:
            notes.append("以下定额编号在消耗量库中查不到，未计入本表：%s。"
                         % "、".join(miss))
        return [note, grand], notes, {"合价": NO_AMOUNT}

    rows: list[dict] = []
    seq = 0
    for cat in _RS.CATEGORY_ORDER:
        seg = [x for x in items if x["类别"] == cat]
        if not seg:
            continue
        for x in seg:
            seq += 1
            rows.append({
                "序号": seq, "类别": x["类别"], "名称": x["名称"],
                "规格型号": "", "单位": x["单位"],
                "数量": x["数量"], "单价": x["单价"], "合价": x["合价"],
                "备注": x["备注"], "source": x["source"],
            })
        seg_total = round(sum(x["合价"] for x in seg), 2)
        rows.append({
            "序号": "小计", "类别": cat, "名称": "%s小计" % cat,
            "规格型号": "", "单位": "",
            "数量": "", "单价": "", "合价": seg_total, "备注": "",
            "source": TOTAL_ROW,          # 小计是同一笔钱的另一种说法，不得再被相加
        })
    total_amount = round(got["total"], 2)
    rows.append({
        "序号": TOTAL_ROW, "类别": "总计", "名称": "人工＋材料＋机械 合计",
        "规格型号": "", "单位": "", "数量": "", "单价": "",
        "合价": total_amount, "备注": "", "source": TOTAL_ROW,
    })

    # ---- 表脚：关系 + 实测差额 + 数据边界，一条也不许省 ------------------
    notes = []
    fx_block = result.get("分部分项")
    fx = None
    if fx_block is not None:
        try:
            fx = round(float(_std_amount(fx_block)["金额"]), 2)
        except (TypeError, ValueError):
            fx = None
    if fx:
        diff = round(fx - total_amount, 2)
        ratio = abs(diff) / fx
        why = TABLE07_WHY_ROUND if abs(diff) <= 0.05 else TABLE07_WHY_FEE
        notes.append(TABLE07_NOTE.format(
            fx=_money_text(fx), diff=_money_text(diff),
            ratio="{:,.2f}%".format(ratio * 100), why=why))
    else:
        notes.append("本表为定额人材机合计（直接费口径）：数量 = Σ(定额量×消耗量)、"
                     "合价 = Σ(数量×单价)，单价取消耗量库定额单价，不含企业管理费与利润。"
                     "分部分项金额未取到，本表与表-04 的差额无法实测，故不列占比。")
    direct = stats.get("直接费")
    if direct is not None:
        gap = round(total_amount - float(direct), 2)
        text = ("定额单价口径的直接费（Σ 基价×定额量）为 {d} 元，本表合计 {t} 元"
                .format(d=_money_text(direct), t=_money_text(total_amount)))
        if abs(gap) > 0.005 and stats.get("补价行"):
            text += ("，差 {g} 元来自 {n} 行人工补价替换（{names}）：本表按补价出数，"
                     "直接费按定额单价算。").format(
                         g=_money_text(gap), n=len(stats["补价行"]),
                         names="、".join(stats["补价行"]))
        elif abs(gap) > 0.005:
            text += ("，差 {g} 元是逐笔金额按两位小数舍入的累计差（无补价替换）。"
                     .format(g=_money_text(gap)))
        else:
            text += "，两者一致（无补价替换）。"
        notes.append(text)
    if stats.get("未计价行数"):
        notes.append("另有 {n} 行未计价主材/设备（消耗量库类别 4/5，单价为占位值、"
                     "不计入定额基价，涉及 {m} 个子目）未列入本表：它们是甲供/待定价"
                     "主材，进本表就成了假钱。".format(
                         n=stats["未计价行数"], m=stats.get("未计价子目数") or 0))
    if stats.get("多册同名"):
        notes.append("{n} 个定额编号跨多册同名，本表按清单明细的基价锁定单册"
                     "（例：{sample} → {book}），未跨册相加。".format(
                         n=len(stats["多册同名"]),
                         sample=stats["多册同名"][0],
                         book=str(stats["锁册"].get(stats["多册同名"][0]) or "")
                         .split("/")[-1].strip()[:24]))
    if stats.get("基价差异"):
        notes.append("{n} 个子目的库算基价与清单明细基价不符（差 {d} 元），"
                     "可能为组价时换算或换价所致，请核验：{codes}。".format(
                         n=len(stats["基价差异"]),
                         d=_money_text(round(sum(abs(x["库算基价"] - x["清单基价"])
                                                for x in stats["基价差异"]), 2)),
                         codes="、".join(x["定额编号"] for x in stats["基价差异"][:5])))
    if stats.get("换算子目"):
        notes.append("{n} 个子目在组价时做过换算（清单明细三费与消耗量库原始值不符），"
                     "本表按库内原始消耗量汇总，未还原换算结果：{codes}。".format(
                         n=len(stats["换算子目"]),
                         codes="、".join(x["定额编号"] for x in stats["换算子目"][:5])))
    if stats.get("未命中"):
        notes.append("以下定额编号在消耗量库中查不到，未计入本表（不猜、不补）：%s。"
                     % "、".join(stats["未命中"]))
    notes.append("消耗量库无「规格型号」字段（只有人材机编号），「规格型号」列留空；"
                 "规格信息含在名称内。本表只汇总分部分项清单明细，"
                 "措施项目的人材机未纳入（结果未给措施定额量与定额编号）。")
    return rows, notes, {"合价": total_amount}


def _std_reguifei_note(result: dict) -> str:
    """规费段「取不到明细」时写在说明列的文本。"""
    standard = str(result.get("口径") or "")
    if "2024" in standard:
        return "2024 口径无独立规费（并入人工费调整）；compute_multi 未返回规费构成明细"
    return ("明细未提供：结果只给出规费合计，未返回社会保险费/住房公积金/排污费等分项"
            "（2017 口径；需要明细请由取费引擎把规费分项一并返回）")


def _std_table12_rows(result: dict):
    """表-12 规费税金：规费段 + 税金段。

    - 规费段：给了 ``规费明细`` 就按构成列；取不到明细只写「规费（合计）」一行，
      并在说明列写「明细未提供」——「没有明细」与「金额为零」必须一眼分得开。
    - 税金段：税前工程造价 / 计税扣除（若有）/ 计税基数 / 增值税。
      税率**真取** ``result["税率"]``（或税金块里的 ``税率%``），不写死 9%。

    返回 ``(rows, notes, amounts, total)``。
    """
    rows: list[dict] = []
    gf = _std_amount(result.get("规费"))
    detail = result.get("规费明细")
    if isinstance(detail, list) and detail:
        for i, x in enumerate(detail, 1):
            x = x if isinstance(x, dict) else {"金额": x}
            rate = x.get("费率%")
            rate = x.get("费率") if rate is None else rate
            base = x.get("计算基数")
            srcs = x.get("来源专业")
            srcs = [str(s) for s in srcs if str(s)] if isinstance(srcs, (list, tuple)) else []
            note = x.get("说明") or ""
            if not note and srcs:
                # 同名跨专业合并后，基数/费率各专业不同，不能挑一个写上去；
                # 只说明这一行的钱是哪几个单位工程凑出来的。
                note = "来源专业：%s（同名合并）" % "、".join(srcs)
            rows.append({
                "序号": len(rows) + 1,
                "费用项目": (x.get("费用项目") or x.get("项目") or x.get("名称")
                             or "规费明细 %d" % i),
                "计算基数": "" if base is None else round(float(base), 2),
                "税率%": "" if rate is None else float(rate),
                "金额": round(float(_std_amount(x, "金额")["金额"]), 2),
                "税金": "", "合计": "",
                "说明": note,
                "source": x.get("source") or COMPUTED,
            })
    else:
        rows.append({
            "序号": len(rows) + 1, "费用项目": "规费（合计）",
            "计算基数": "", "税率%": "",
            "金额": NO_AMOUNT if result.get("规费") is None else round(gf["金额"], 2),
            "税金": "", "合计": "",
            "说明": _std_reguifei_note(result),
            "source": gf["source"],
        })

    pre_block = result.get("税前造价")
    if pre_block is None:
        pre_block = result.get("税前工程造价")
    pre = _std_amount(pre_block) if pre_block is not None else None
    tax_block = result.get("税金")
    tax = _std_amount(tax_block, "税金") if tax_block is not None else None
    deduct = result.get("计税扣除")
    deduct = float(deduct) if deduct is not None else 0.0
    base = result.get("计税基数")
    if base is None and isinstance(tax_block, dict):
        base = tax_block.get("计税基数")
    if base is None and pre is not None:
        base = round(pre["金额"] - deduct, 2)
    base = None if base is None else round(float(base), 2)
    rate = result.get("税率")
    if rate is None:
        rate = result.get("税率%")
    if rate is None and isinstance(tax_block, dict):
        rate = tax_block.get("税率%")
        if rate is None:
            rate = tax_block.get("税率")
    grand = _std_project_grand(result)
    if grand is None and tax is not None and pre is not None:
        grand = round(pre["金额"] + tax["金额"], 2)

    if pre is not None:
        rows.append({
            "序号": len(rows) + 1, "费用项目": "税前工程造价",
            "计算基数": "", "税率%": "",
            "金额": round(pre["金额"], 2), "税金": "", "合计": "",
            "说明": "与表-08 项目级税前工程造价同源",
            "source": pre["source"],
        })
    if abs(deduct) > 0.005:
        rows.append({
            "序号": len(rows) + 1, "费用项目": TABLE12_DEDUCT_LABEL,
            "计算基数": "", "税率%": "",
            "金额": round(-deduct, 2), "税金": "", "合计": "",
            "说明": "计税基数 = 税前工程造价 − 本项",
            "source": (tax_block.get("source") if isinstance(tax_block, dict) and
                       tax_block.get("source") else COMPUTED),
        })
    if base is not None:
        rows.append({
            "序号": len(rows) + 1, "费用项目": TABLE12_BASE_LABEL,
            "计算基数": "", "税率%": "",
            "金额": base, "税金": "", "合计": "",
            "说明": ("税前工程造价 − 计税扣除" if abs(deduct) > 0.005
                     else "与税前工程造价相同（未扣专业工程暂估价）"),
            "source": COMPUTED,
        })
    if tax is not None:
        mode = str(result.get("计税") or "").strip()
        label = "增值税（%s）" % mode if mode else "增值税"
        rows.append({
            "序号": len(rows) + 1, "费用项目": label,
            "计算基数": base if base is not None else "",
            "税率%": "" if rate is None else float(rate),
            "金额": "",
            "税金": round(tax["金额"], 2),
            "合计": grand if grand is not None else "",
            "说明": (tax_block.get("计税依据") if isinstance(tax_block, dict)
                     and tax_block.get("计税依据") else "按税率计取"),
            "source": tax["source"],
        })

    notes = [TABLE12_NOTE]
    if tax is None:
        notes.append("本工程未取到税金数据（缺税率/缺计税基数），税金与合计记「—」，"
                     "不以 0.00 冒充。")
    total = {
        "税金": round(tax["金额"], 2) if tax is not None else NO_AMOUNT,
        "合计": grand if (grand is not None and tax is not None) else NO_AMOUNT,
    }
    return rows, notes, ("税金", "合计"), total


_STD_WIDTHS = {"序号": 6, "清单编码": 16, "清单名称": 30, "项目特征": 40,
               "单位": 8, "工程量": 11, "综合单价": 13, "合价": 15, "source": 20,
               DEPENDS_COL: 12,
               "单位工程": 32, "清单项数": 10, "分部分项": 15, "材料价差": 14,
               "管理费与利润": 16, "措施项目": 15, "未归属差额": 14,
               "其他项目": 13, "规费": 13, "税前工程造价": 16, "税金": 14,
               "合计": 16, "分摊税率%": 11, "项目名称": 24, "计算基础": 20, "费率%": 9,
               "费用项目": 32, "计算基数": 16, "金额": 14, "说明": 52,
               "依据": 30, "计税依据": 16, "计税基数": 15, "备注": 34}


def _std_no_detail_note(title: str) -> str:
    """表-04/09 明细缺失时的说明行文本（写清「没有明细」，而不是「金额为零」）。"""
    return ("%s：本工程为多专业汇总，无逐条清单明细，分部分项合计见表-08"
            % ("分部分项明细" if "04" in title else "综合单价明细"))


def _std_sheet(wb, title: str, cols, rows: list[dict], amounts=(), total=None,
               no_detail: bool = False, notes=(), own_total: bool = False):
    """表头在第 1 行（不设大标题行），数据从第 2 行起，最后一行合计。

    ``total`` 给定时覆盖合计行对应列的默认求和值（多专业表-08 用项目级权威值，
    见 `_std_summary_total`）；其余列仍按 ``amounts`` 求和。

    ``own_total=True``（表-07）：``rows`` 里已经自带「小计 / 合计」行，本函数**不再**
    追加合计行，只把首列写「小计」「合计」的行加粗。表-07 的分段小计与总计是
    按类别算的，不是对整列求和——再追加一行自动合计就成了第二本账。

    ``no_detail=True``（表-04/09 无逐条清单明细）：不求和、不写 0.00。金额列一律
    写 ``NO_AMOUNT``，并先插一行说明——「没有明细」与「金额为零」必须一眼分得开。
    说明行不带金额，``source`` 留空，不参与来源统计。

    ``source`` 列出现非枚举取值（`_std_merge` 透传的第三种来源）时，合计行**之后**
    再补一行表脚说明（`SOURCE_FOOTNOTE`）：那一行的 ``source`` 仍是 ``合计``，
    表脚是「注」。正常成果书（只有两个合法取值）一个字节都不多。

    ``notes``：调用方指定的表脚说明（如分专业税金分摊口径），同样写在合计行之后，
    首列写「注」，``source`` 留空——表脚不是数据行，不参与任何求和或来源统计。
    """
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    ws = wb.create_sheet(title)
    ws.append(list(cols))
    if no_detail:
        note = {c: "" for c in cols}
        if "序号" in cols:
            note["序号"] = NO_AMOUNT
        label = "清单名称" if "清单名称" in cols else cols[min(1, len(cols) - 1)]
        note[label] = _std_no_detail_note(title)
        for c in amounts:
            note[c] = NO_AMOUNT
        ws.append([note.get(c, "") for c in cols])
    for r in rows:
        ws.append([r.get(c, "") for c in cols])

    bold_rows = set()
    if own_total:
        # 自带小计/总计：末行是总计，首列写「小计」的行也加粗
        total_row_idx = ws.max_row
        bold_rows = {total_row_idx}
        for i, r in enumerate(rows, start=2):
            if str(r.get(cols[0]) or "").strip() in ("小计", TOTAL_ROW):
                bold_rows.add(i)
    else:
        row_total = {c: "" for c in cols}
        row_total[cols[0]] = TOTAL_ROW
        for c in amounts:
            if no_detail:
                row_total[c] = NO_AMOUNT
                continue
            # 列里只要有一格是占位符，这一列的合计就写占位符：
            # `float("—")` 会抛错，`or 0` 会把「没有值」静默算成 0.00 —— 两种都不是真话。
            if any(r.get(c) == NO_AMOUNT for r in rows):
                row_total[c] = NO_AMOUNT
            else:
                row_total[c] = round(
                    sum(float(r.get(c) or 0) for r in rows), 2)
        if DEPENDS_COL in cols:
            # 合计行自己也要表态：任一行含源表依赖，这笔钱的基数里就混了源表值
            row_total[DEPENDS_COL] = any(bool(r.get(DEPENDS_COL)) for r in rows)
        for k, v in (total or {}).items():
            if k in row_total:
                row_total[k] = v
        row_total["source"] = TOTAL_ROW
        ws.append([row_total.get(c, "") for c in cols])
        total_row_idx = ws.max_row
        bold_rows = {total_row_idx}

    # 表脚：source 列一旦出现非枚举取值（透传的第三种来源），就必须在表上说出来。
    # 只把原值写进某一行等于「看得见但没人看」—— 这一行是把「可见」兑现成「可见」。
    unknown = []
    for r in rows:
        v = r.get("source")
        text = "" if v is None else str(v).strip()
        if text and text not in SOURCES and text != TOTAL_ROW and text not in unknown:
            unknown.append(text)
    foot_texts = list(notes or ())
    if unknown:
        foot_texts.append(SOURCE_FOOTNOTE % "、".join(unknown))
    for text in foot_texts:
        foot = {c: "" for c in cols}
        foot[cols[0]] = "注"
        label = ("清单名称" if "清单名称" in cols
                 else "名称" if "名称" in cols else cols[min(1, len(cols) - 1)])
        foot[label] = text
        ws.append([foot.get(c, "") for c in cols])

    for c in ws[1]:
        c.font = Font(name="宋体", size=9, bold=True)
        c.alignment = Alignment(horizontal="center", vertical="center")
        c.fill = PatternFill("solid", fgColor="F2F2F2")
    for row in ws.iter_rows(min_row=2, max_row=ws.max_row):
        for c in row:
            c.font = Font(name="宋体", size=9, bold=row[0].row in bold_rows)
            c.alignment = Alignment(vertical="center", wrap_text=True)
    for i, name in enumerate(cols, start=1):
        ws.column_dimensions[get_column_letter(i)].width = _STD_WIDTHS.get(name, 14)
    ws.freeze_panes = "A2"
    return ws


def export_standard(result: dict, path: str, *, allocate_tax: bool = True,
                    resource_db: str | None = None) -> str:
    """把结果写成**江西标准造价成果书**（表-03/04/07/08/09/11/12/13，每表带 source 列）。

    表顺序即江西标准顺序：``表-03 → 表-04 → 表-07 → 表-08 → 表-09 → 表-11 → 表-12
    → 表-13``。表-01/02/05/06/10 尚未实现（封面/总说明/措施汇总/其他项目/主要材料）。

    输入 ``result`` 口径（与 ``full_cost.build()`` / ``reconcile()`` 产出兼容）::

        result = {
          "工程名称": str,
          "清单明细":   [{"清单编码","清单名称","项目特征","单位","工程量",
                          "综合单价","合价","source","note"}],
          "措施项目":   [{"名称","单位","工程量","计算基础","费率%","合价",
                          "依据","source","note"}],
          "其他项目":   {"金额","source"} | 数值,
          "规费":       {"金额","source"} | 数值,
          "税前造价":   {"金额","source","depends_on_source"} | 数值,
          "税金":       {"计税依据","计税基数","税率%","税金","合计","source","note"},
          "工程总造价": {"金额","source"} | 数值,
          "分专业":     [{"单位工程","分部分项","总价措施费",...}]（可选）
        }

    缺项不抛错：未给金额按 0.0 出、未给 ``source`` 按 ``computed`` 记（本函数不替调用方
    猜「这是抄来的」——凭空造一笔污染指控和凭空洗白一样坏）。真正的来源必须由
    ``provenance.mark()`` 在算的时候打上。

    ``allocate_tax=True``（默认）：表-08 的分专业行补上 税金/合计，口径是**按各专业
    税前工程造价占比分摊项目级税金**，不是各专业独立计税；表脚写明这一点，并给出
    「分摊税率＝分摊税金÷该专业税前」。``False`` 时与旧行为一字不差（分专业行留空、
    不多列、不加表脚），供需要「原始未分摊」对照的场合使用。

    ``resource_db``：表-07 查消耗量用的库（默认 ``resource_summary.DB``，即
    ``out/sjms_quota.sqlite``，只读打开）。测试用夹具库时传这个参数，
    出件逻辑不用改。

    返回写出的路径（与原路径一致，便于链式调用）。
    """
    from openpyxl import Workbook

    result = result if isinstance(result, dict) else {}
    bills = _std_bills(result)
    measures = _std_measures(result)
    tax_rows = _std_tax_rows(result)
    summary, summary_notes = _std_summary_rows(result, bills, measures,
                                               allocate_tax=allocate_tax)
    # 多专业（一专业一行）时合计行取项目级权威值；单专业时合计行就是那一行之和
    summary_total = _std_summary_total(result, summary) \
        if isinstance(result.get("分专业"), list) and result.get("分专业") else None

    bill_cols = ["序号", "清单编码", "清单名称", "项目特征", "单位", "工程量",
                 "综合单价", "合价", "source"]
    summary_cols = ["序号", "单位工程", "清单项数", "分部分项", "材料价差",
                    "管理费与利润", "措施项目", "其他项目", "规费", "未归属差额",
                    "税前工程造价", "税金", "合计"]
    if allocate_tax:
        summary_cols += ["分摊税率%", "备注"]
    summary_cols += [DEPENDS_COL, "source"]
    unit_cols = ["序号", "清单编码", "清单名称", "单位", "工程量", "综合单价",
                 "合价", "source"]
    measure_cols = ["序号", "项目名称", "单位", "工程量", "计算基础", "费率%",
                    "合价", "依据", "source"]
    tax_cols = ["序号", "计税依据", "计税基数", "税率%", "税金", "合计", "备注",
                DEPENDS_COL, "source"]
    table03_cols = ["序号", "单位工程", "分部分项", "措施项目", "其他项目",
                    "规费", "未归属差额", "税金", "合计", "source"]
    table12_cols = ["序号", "费用项目", "计算基数", "税率%", "金额", "税金",
                    "合计", "说明", "source"]

    # 表-03 单项工程汇总 / 表-12 规费税金（金额与口径全部从 result 取）
    (table03_rows, table03_notes,
     table03_amounts, table03_total) = _std_table03_rows(
        result, bills, measures, allocate_tax=allocate_tax)
    (table12_rows, table12_notes,
     table12_amounts, table12_total) = _std_table12_rows(result)

    # 表-07 人工材料机械汇总：逐条查消耗量库（只读）。没有定额编号时本函数自己给出
    # 「无清单明细，无法汇总」+ 占位符，故不参与 no_detail（那是表-04/09 的口径）。
    table07_rows, table07_notes, table07_total = _std_table07_rows(result, db=resource_db)

    # 表-04/09 没有逐条清单明细时：不写「合计 0.00」，改插说明行 + 金额占位符。
    # 这两张表与表-08 是同一本成果书，写 0.00 等于对客户说「分部分项为零」。
    no_detail = not bills
    wb = Workbook()
    wb.remove(wb.active)
    # 顺序即江西标准成果书顺序：03 → 04 → 07 → 08 → 09 → 11 → 12 → 13
    _std_sheet(wb, STANDARD_SHEETS[0], table03_cols, table03_rows,
               amounts=table03_amounts, total=table03_total, notes=table03_notes)
    _std_sheet(wb, STANDARD_SHEETS[1], bill_cols, bills, amounts=("合价",),
               no_detail=no_detail)
    _std_sheet(wb, SHEET_07, RS07_COLS, table07_rows,
               total=table07_total, notes=table07_notes, own_total=True)
    _std_sheet(wb, STANDARD_SHEETS[3], summary_cols, summary, amounts=("合计",),
               total=summary_total, notes=summary_notes)
    _std_sheet(wb, STANDARD_SHEETS[4], unit_cols, bills, amounts=("合价",),
               no_detail=no_detail)
    _std_sheet(wb, STANDARD_SHEETS[5], measure_cols, measures, amounts=("合价",))
    _std_sheet(wb, STANDARD_SHEETS[6], table12_cols, table12_rows,
               amounts=table12_amounts, total=table12_total, notes=table12_notes)
    _std_sheet(wb, STANDARD_SHEETS[7], tax_cols, tax_rows,
               amounts=("计税基数", "税金", "合计"))

    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    wb.save(path)
    return path


def main() -> int:
    import importlib.util
    here = os.path.dirname(os.path.abspath(__file__))
    spec = importlib.util.spec_from_file_location("fc", os.path.join(here, "full_cost.py"))
    fc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fc)
    project = {"专业": "建筑工程", "结构类型": "框架结构", "檐高": 45, "建筑面积": 8000,
               "层高": 4.2, "清单": [{"名称": "现浇混凝土矩形梁", "单位": "m3", "工程量": 120,
                                      "定额": "FJ17-5-17"}],
               "混凝土": [{"构件": "梁", "体积": 120, "b": 0.3, "h": 0.6}],
               "大型机械": [{"机型": "自升式塔式起重机", "台次": 1}]}
    r = fc.build(project, {"计税": "一般计税", "税率": 9})
    out = export(r, os.path.join(ROOT, "造价资料采集-江西", "00_清单", "造价成果示例.xlsx"))
    print("总造价 %s → %s" % (format(r["工程总造价"], ",.2f"), out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
