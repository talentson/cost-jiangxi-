# -*- coding: utf-8 -*-
r"""阶段 4 Task 4.2：组价结果导出包（表-04 / 表-08 / 表-09，能出则带表-11 / 表-13）。

**不新写一套报表格式**：表-04 直接调 `tools/pricing_cli.write_table04()` 原样生成后再并进同一个
工作簿；出表闸门（退出码、禁止出件形态、失败原因）也全部调 `pricing_cli` 里的同一批函数。
这样「网页接口给的原因」与「件抬头写的原因」是同一处算出来的，不是两份。

抬头规则（阶段 4 规格，与 Task 4.1 同一口径）：
  · 2013 / 2017 / 2024 件 → 状态一律含「待核实」，且全件不得出现「可用」「审定」
  · 2008 件 → 门禁通过时按 result.status（可为「可用」）；门禁不通过时抬头带原因
  · 缺项件（取不到定额价 / 清单未挂定额）→ 无可用总造价：总造价处写「缺源·不出数」，不写 0.00

写域：本文件属计价文书（tools\reports）。引擎与 web 只 import，不改这里。

用法：
    from tools.reports.export_pack import build_pack
    info = build_pack(project, result, caliber=caliber, out_path=Path("out/xx.xlsx"),
                      project_name=project.name, profession="建筑工程")
    info["status"] / info["reason"] / info["gate"]["code"] / info["sheets"]
"""
from __future__ import annotations

import re
import tempfile
from decimal import Decimal
from pathlib import Path

from openpyxl import Workbook, load_workbook

from tools.pricing_cli import (
    artifact_forbidden,
    count_quotas,
    exit_code_for_price,
    failure_reasons,
    is_2024_caliber,
    quota_priced_count,
    write_table04,
)

PENDING = "待核实"
MISSING = "缺源·不出数"
FORBIDDEN_WORDS = ("可用", "审定")
# 2013 与 2017 同属「有价可算但不得出审定件」的一侧（阶段 4 规格）；2024 本来就必须待核实。
PENDING_CALIBERS = ("2013", "2017", "2024")

# --------------------------------------------------------------------------- 工程量口径
# 与「清单标准口径」（caliber=2013/2017/2024）不是一回事。这里说的是**量**的基数：
#   按清单量折算：定额单位量＝表-09 含量×表-08 清单量，A＝Σ(定额基价×定额单位量)
#   单条/按件：  A＝Σ(定额基价×1)，总价随按件人工变（19#楼 64/78 即此口径）
# 19#楼三组数都 check=0.00 闭合（每组是一次独立复算，不得跨组拼对）：
#   · 按清单量折算：A=19,928.70、总价=26,354.39；
#   · 单条/按件·库内基价：A=5,246.48、人工=744.48、总价=6,938.11；
#   · 单条/按件·接人工 64/78 后：A=6,529.52、人工=2,027.52、总价=8,634.87。
# 差异是量纲，不是算错；对外同时引用时必须各自带标签（T-20261122-003 验收 1）。
QTY_BASIS_LIST = "按清单量折算口径"
QTY_BASIS_SINGLE = "单条/按件口径"
QTY_BASIS_TAGS = (QTY_BASIS_LIST, QTY_BASIS_SINGLE, "定额价口径")
_MONEY_RE = re.compile(r"\d[\d,]*\.\d{2}")


def _has_money(row) -> bool:
    """这一行有没有金额（数值或带两位小数的数字串）。"""
    for v in row:
        if isinstance(v, bool):
            continue
        if isinstance(v, (int, float, Decimal)):
            return True
        if isinstance(v, str) and _MONEY_RE.search(v):
            return True
    return False


def assert_caliber_labeled(rows, *, where: str = "") -> None:
    """凡「总造价/总价」与金额同现的一行，同格必须有工程量口径标签。

    反面就是本次要防的形态：只给一个未标明口径的「总造价 26,354.39」，
    读者会拿它去对另一套（单条/按件·接人工后的 8,634.87），然后当成互相打脸。
    """
    for row in rows:
        text = " | ".join(str(v) for v in row if v is not None)
        # 「总价措施费」是费项名，不是总价；先剔掉再判，否则合法行名会被误杀
        # （2026-11-22 实测：表-13 的「措施项目费（单价措施费＋总价措施费）」命中过）。
        probe = text.replace("总价措施", "措施")
        if ("总造价" not in probe) and ("总价" not in probe):
            continue
        if not _has_money(row):
            continue
        if not any(tag in text for tag in QTY_BASIS_TAGS):
            raise AssertionError(
                "%s 的总价数字未标工程量口径：%r（须标「%s」或「%s」）"
                % (where or "材料", text, QTY_BASIS_LIST, QTY_BASIS_SINGLE))


def _assert_workbook_labeled(wb) -> None:
    """把机检落到整份件：抬头、明细、结论页都过一遍，防止只改说明页。"""
    for ws in wb.worksheets:
        assert_caliber_labeled(
            [list(r) for r in ws.iter_rows(values_only=True)],
            where="页「%s」" % ws.title,
        )


def caliber_rows(result, g: dict, *, qty_basis: str = QTY_BASIS_LIST,
                 alt_calibers: list[dict] | None = None) -> list[list]:
    """出表说明里的口径对照块：本件口径 + 外部对照口径 + 引用规则。

    `alt_calibers` 由调用方给（它知道外部材料引的是哪套数），每项是一次独立复算：
      {"label": "单条/按件口径·库内基价", "A": "5,246.48", "labor": "744.48",
       "total": "6,938.11", "source": "…"}
      {"label": "单条/按件口径·接人工（请求传入）", "A": "6,529.52", "labor": "2,027.52",
       "total": "8,634.87", "source": "…"}
    同一行的 A/人工/总价是同一次复算，跨行不得拼成一对；
    不给也要写明「另一套存在、不得互否」，不能装作只有一套。
    """
    fee = result.fee or {}
    total = fee.get("M", fee.get("总造价"))
    if total is None:
        try:
            total = result.total()
        except Exception:
            total = None
    a_val = fee.get("A")
    if g.get("total_ok") and total is not None:
        total_disp = "%s=%s" % ("总价（%s）" % qty_basis, total)
        a_disp = "A=%s" % (a_val if a_val is not None else MISSING)
    else:
        total_disp = "%s（本次不出数）" % MISSING
        a_disp = "A=%s" % MISSING

    rows: list[list] = [
        ["工程量口径（本件）",
         "%s —— 定额单位量＝表-09 含量×表-08 清单量；A＝Σ(定额基价×定额单位量)" % qty_basis],
        ["本件总造价（%s）" % qty_basis, "%s；%s" % (total_disp, a_disp)],
    ]
    alts = list(alt_calibers or [])
    if alts:
        for i, alt in enumerate(alts, 1):
            label = str(alt.get("label") or "").strip()
            # 对照数也是「总价」：给了数字却没标口径的条目必须被拒，不能靠「对照口径N」
            # 这种序号蒙混（T-20261122-005 验收 3）。
            has_numbers = any(alt.get(k) not in (None, "") for k in ("A", "labor", "total"))
            if has_numbers and not any(tag in label for tag in QTY_BASIS_TAGS):
                raise AssertionError(
                    "对照口径%d 给出了数字但未标工程量口径：%r（须标「%s」或「%s」）"
                    % (i, label or alt, QTY_BASIS_LIST, QTY_BASIS_SINGLE))
            if not label:
                label = "对照口径%d" % i
            parts = []
            for key, shown in (("A", "A"), ("labor", "人工"), ("total", "总价")):
                if alt.get(key) not in (None, ""):
                    parts.append("%s=%s" % (shown, alt[key]))
            if alt.get("source"):
                parts.append(str(alt["source"]))
            rows.append(["对照口径%d：%s" % (i, label),
                         "%s；与本件不同量纲，各自闭合，不得互证/互否" % "；".join(parts)])
    else:
        rows.append(["对照口径：%s（外部材料若引用）" % QTY_BASIS_SINGLE,
                     "A＝Σ定额基价（不乘清单量），总价随按件人工变；本件不采用该口径。"
                     "两套数各自闭合，差异是量纲不是算错；引用时各自标口径，不得用一个否定另一个"])
    rows.append(["两套口径的引用规则",
                 "任一「总造价/总价」必须同格带口径标签；不得只写一个未标口径的总价；"
                 "同一行的 A/人工/总价是同一次复算，跨行不得拼成一对；"
                 "两套数各自闭合（check 为 0）时不得互证/互否"])
    return rows


# --------------------------------------------------------------------------- 闸门（与接口同源）


def _source_unpriced(project) -> bool:
    """导出件是否不含价：全部清单的综合单价与合价都为 0/空。

    2026-11-20 实测：本机 81 个 GBQ4 导出件表-08 都不带价（导出走的是「工程量清单」报表方案，
    该方案天生不带价），但归档注释 ProjectAmount 非零 —— 工程本体有金额，行级明细在加密容器里取不到。
    这种件我们组价出来的数**没有源件金额可对**，出件必须写
    「金额待核实：导出件为工程量清单方案，不含价；行级明细在加密容器，无锚可对」，
    否则会被读成能拿去对账的数。**不许写成「原件未组价／源工程未组价」**——那是越界定性。
    """
    seen = False
    for unit in project.units:
        for sec in unit.sections:
            for bill in sec.bills:
                seen = True
                if _dec(bill.price) != 0 or _dec(bill.amount) != 0:
                    return False
    return seen


def gate(project, result, caliber: str | None) -> dict:
    """一次算出「能不能出、为什么不能出、抬头写什么」。**接口与件必须都取这一份。**

    返回的 `reason` 同时用于：web 响应里的 reason 字段、件抬头「状态」括号内的原因、
    以及控制台/日报的那句「未出可用的总造价」。

    **原因必须按病因分开写**（测试 2026-11-20 抓到的矛盾：`total=8,634.87` 已出数，
    status 却写「该体系未取到任何定额价」）。`code != 0` 有四种病因，不能一句话盖住：
      ① 清单未挂定额 ② 挂了但一条价都没取到 ③ 取到价了但有费项缺源 ④ 恒等式不闭合
    只有 ② 才允许出现「未取到任何定额价」。
    """
    n_quota = count_quotas(project)
    code = exit_code_for_price(result, n_quota)
    forbidden = artifact_forbidden(result, n_quota) or ""
    reasons = failure_reasons(result, n_quota) or []
    priced = quota_priced_count(result, n_quota)

    causes: list[str] = []
    if n_quota <= 0:
        causes.append("无可组价定额（清单未挂定额）")
    elif priced <= 0:
        causes.append("该体系未取到任何定额价")
    fee_missing = sorted(getattr(result, "fee_missing", set()) or [])
    # 一条价都没取到时，「缺源组成项」全是它的后果，逐项列只会把主因淹掉 → 只留主因一句。
    if fee_missing and priced > 0:
        causes.append("缺源组成项：" + "、".join(fee_missing))
    try:
        complete = bool(result.total_complete())
    except Exception:
        complete = True
    if not complete:
        causes.append("总造价组成项不全")
    if result.check() != 0:
        causes.append("恒等式不闭合（check=%s）" % result.check())

    base = PENDING if _is_pending(caliber, result) else str(result.status or "")
    if code != 0 and causes:
        base = "%s（%s）" % (base or PENDING, "；".join(causes))
    elif code != 0:
        base = str(base or result.status or "")

    # 导出件不含价：我们出的数没有源件金额可对。这条不改变「算没算出来」，
    # 只改变「这个数能不能拿去对账」—— 所以加在抬头末尾，也单列一行进步骤说明。
    # 措辞与 tools\web\v1_workbench.py（界面 13:20 已改）统一：**不写「原件未组价」**——
    # 导出走的是「工程量清单」报表方案，该方案天生不带价，说成「未组价」是越界定性
    # （数据侧 13:05 更正、Chief 派活单 §七.5）。
    src_unpriced = _source_unpriced(project)
    if src_unpriced:
        base = ("%s（金额待核实：导出件为工程量清单方案，不含价；"
                "行级明细在加密容器，无锚可对）" % (base or PENDING))

    reason = "；".join(reasons) if reasons else forbidden
    return {
        "code": code,                 # 0=可出件；1=缺项但结构可出；其它同 CLI
        "forbidden": forbidden,       # 非空＝这张表里的数不成立，整份不出
        "reasons": reasons,
        "reason": reason,
        "causes": causes,             # 抬头括注用的分病因措辞（与 status 同源）
        "quota_count": n_quota,
        "priced": priced,
        "source_unpriced": src_unpriced,
        "status": base,
        "total_ok": code == 0,        # 只有 0 才有「可用总造价」
    }


def _is_pending(caliber: str | None, result) -> bool:
    cal = str(caliber or "")
    if cal in PENDING_CALIBERS:
        return True
    if is_2024_caliber(cal):
        return True
    # 体系自带 pending 语义时也按待核实（不改引擎，只读它给的值）
    return str(getattr(result, "status", "") or "") == PENDING


def assert_no_forbidden(text: str, caliber: str | None, *, where: str = "") -> None:
    """待核实口径的件里，抬头/结论区不得出现「可用」「审定」（阶段 4 硬规格）。"""
    if not _is_pending(caliber, _NullResult()):
        return
    hit = [w for w in FORBIDDEN_WORDS if w in str(text or "")]
    if hit:
        raise AssertionError(
            "%s 出现禁用词 %s：%r（2013/2017/2024 件不得出现「可用」「审定」）"
            % (where or "件", "/".join(hit), text)
        )


class _NullResult:
    status = ""


# --------------------------------------------------------------------------- 单元格取值


def _money(value, *, ok: bool = True):
    """金额格：ok=False 或值为 None 时写「缺源·不出数」，绝不写 0.00 冒充。"""
    if not ok or value is None:
        return MISSING
    if isinstance(value, Decimal):
        return float(value)
    return value


def _dec(value) -> Decimal:
    if isinstance(value, Decimal):
        return value
    if value in (None, ""):
        return Decimal("0")
    return Decimal(str(value))


# --------------------------------------------------------------------------- 各表内容


def _rows_t08(project, result, g: dict, qty_basis: str = QTY_BASIS_LIST) -> list[list]:
    """表-08：分部分项工程和单价措施项目清单与计价表（一张平表）。"""
    heads = ["序号", "项目编码", "项目名称", "项目特征", "计量单位", "工程量", "综合单价", "合价"]
    rows = [heads]
    total = Decimal("0")
    ok = g["total_ok"]
    seq = 0
    for unit in project.units:
        for sec in unit.sections:
            for bill in sec.bills:
                seq += 1
                rows.append([
                    seq, bill.code, bill.name, (bill.feature or "").strip(),
                    bill.unit, _dec(bill.qty),
                    _money(bill.price, ok=ok),
                    _money(bill.amount, ok=ok),
                ])
                total += _dec(bill.amount)
    fee_a = (result.fee or {}).get("A")
    rows.append(["合计（%s）" % qty_basis, "", "", "", "", "", "",
                 _money(fee_a if fee_a is not None else total, ok=ok)])
    rows.append(["注：本表合价合计＝%s（Σ综合单价×清单量）；"
                 "%s的定额价 A 不在此表汇总，引用时各自标口径。" % (qty_basis, QTY_BASIS_SINGLE)])
    return rows


def _rows_t09(project, result, g: dict) -> list[list]:
    """表-09：综合单价分析表（清单 + 其下定额子目，平表）。

    本包只出「定额编号/名称/单位/数量/单价/合价」六列 —— 人材机组成**本次组价未按子目给出**
    （PriceResult 只到工程级 parts），所以那几列不设，表尾注明「未提供，不编造」。

    单价/合价：导入件里的 `QuotaItem.price/amount` 多为 0（源表-09 不按子目带价），
    **0 表示「没带价」，不是「算出来是 0」**，一律写「缺源·不出数」——
    写 0.00 会让读者以为这一条算过了。
    """
    heads = ["序号", "清单编码", "清单名称", "定额编号", "定额名称", "单位", "数量", "单价", "合价"]
    rows = [heads]
    ok = g["total_ok"]
    seq = 0
    for unit in project.units:
        for sec in unit.sections:
            for bill in sec.bills:
                if not bill.quotas:
                    continue
                for q in bill.quotas:
                    seq += 1
                    price_ok = ok and bool(q.price)
                    amount_ok = ok and bool(q.amount)
                    rows.append([seq, bill.code, bill.name, q.no, q.name, q.unit or "",
                                 _dec(q.qty),
                                 _money(q.price if q.price else None, ok=price_ok),
                                 _money(q.amount if q.amount else None, ok=amount_ok)])
    if len(rows) == 1:
        rows.append(["（本工程清单未挂定额，无综合单价分析数据）"] + [""] * (len(heads) - 1))
    rows.append(["注：人材机组成未由本次组价按子目提供，本表不设该列；"
                 "子目单价/合价导入件未带时写「%s」，不写 0.00。" % MISSING])
    return rows


def _rows_t11(project, qty_basis: str = QTY_BASIS_LIST) -> list[list] | None:
    """表-11：总价措施项目清单与计价表。工程里没有措施段时返回 None（能出则带）。"""
    heads = ["序号", "项目名称", "计算基础", "费率(%)", "金额"]
    rows = [heads]
    seq = 0
    for unit in project.units:
        for sec in unit.sections:
            if "措施" not in (sec.name or ""):
                continue
            for bill in sec.bills:
                seq += 1
                rows.append([seq, bill.name, (bill.feature or "").strip(), "", _dec(bill.amount)])
    if seq == 0:
        return None
    rows.append(["合计（%s）" % qty_basis, "", "", "", sum(_dec(r[4]) for r in rows[1:])])
    return rows


def fee_vocabulary(result, profession: str = "") -> tuple[dict, str]:
    """费用行名族：**按体系（定额序列）分派，不按清单口径分派**（Chief 2026-11-20 定）。

    为什么必须按体系：这本工程是「2013 清单 + 2004 定额」的混合口径，清单口径是 2013、
    取费却走 2004 的 A–M 行。若按 caliber 分派，表-13 会印成 2017 的六项名，
    读者会以为这本用的是 2017 费率。

    返回 (labels, family)：
      ("2004 取费 A–M", …)   体系为 jx-2008-2004 或定额序列 jx-2004（含 jx-2013-2004）
      ("2017 取费六项", …)   体系为 jx-2013-2017 或定额序列 jx-2017
      ("2024 待核实", {})    2024 口径：行名不套用任何一套（一律留键、金额待核实）
    """
    sid = str(getattr(result, "system_id", "") or "")
    series = ""
    try:
        from tools.engine.system_registry import get_system
        series = str(getattr(get_system(sid), "quota_series", "") or "")
    except Exception:
        series = ""                     # 未登记的体系（如正在补的 jx-2013-2004）不拦，按 id 兜底

    def _is_2004() -> bool:
        return series == "jx-2004" or sid == "jx-2008-2004" or "2004" in sid

    def _is_2017() -> bool:
        return series == "jx-2017" or sid == "jx-2013-2017"

    if _is_2004():
        try:
            from tools.engine.pricing import fee_labels_2008
            labels, _order = fee_labels_2008(profession or getattr(result, "profession", ""))
            return dict(labels), "2004 取费 A–M"
        except Exception:
            return {}, "2004 取费 A–M（行名取不到：%s 无费用文件标签）" % sid
    if _is_2017():
        labels: dict = {}
        try:
            from tools.reports import caliber_profile as CP
            rows = CP.CALIBERS["2013"]["fee_rows"]
            labels = {key: name for _no, name, key in rows}
            # 2013 体系的 PriceResult.fee 用中文短键（分部分项/措施/其他/规费/税金/总造价），
            # 口径包登记的是字母键 + 规范名。这里按「规范名以短键开头」补一次映射，
            # 只影响表格里显示的名字，金额仍按本来的键取 —— 补不上就留空，不猜。
            for k in (getattr(result, "fee", {}) or {}):
                if k in labels:
                    continue
                for _no, name, _key in rows:
                    if str(name).startswith(str(k)):
                        labels[k] = name
                        break
            # 两条前缀匹配抓不到的，用口径包同名行显式补：它们不是「另一个费项」，是汇总口径的写法差异。
            #   「措施」＝单价措施费(B)＋总价措施费(C) 两项之和，故名字里写明组成，不冒充单行；
            #   「总造价」＝口径包里的「工程总造价」(M)。
            # 补不上的（如 2024）一律留空，不猜。
            if "措施" in (getattr(result, "fee", {}) or {}):
                labels.setdefault("措施", "措施项目费（单价措施费＋总价措施费）")
            if "总造价" in (getattr(result, "fee", {}) or {}):
                labels.setdefault("总造价", "工程总造价")
        except Exception:
            pass
        return labels, "2017 取费六项"
    if "2024" in sid or str(getattr(result, "system_id", "")) == "jx-2024-pending":
        return {}, "2024 待核实"
    return {}, "未知体系（不套用任何行名族）"


def _rows_t13(result, g: dict, caliber: str | None = None, profession: str = "",
              qty_basis: str = QTY_BASIS_LIST) -> list[list]:
    """表-13：规费、税金项目清单计价表。取组价结果的费用项，缺源的写「缺源·不出数」。

    行名族按**体系**给（见 `fee_vocabulary`），不按清单口径 —— 混合口径件必须印 2004 的 A–M。
    """
    heads = ["序号", "费用键", "项目名称", "金额"]
    labels, family = fee_vocabulary(result, profession)
    rows = [heads]
    seq = 0
    ok = g["total_ok"]
    missing_keys = set(getattr(result, "fee_missing", set()) or set())
    for key, value in (result.fee or {}).items():
        seq += 1
        k_ok = ok and key not in missing_keys
        lab = labels.get(str(key), "")
        if str(key) in ("M", "总造价") or "总造价" in str(lab):
            lab = "%s（%s）" % (lab or "工程总造价", qty_basis)
        rows.append([seq, str(key), lab, _money(value, ok=k_ok)])
    if seq == 0:
        rows.append(["（本次组价未产出费用项）", "", "", MISSING])
    rows.append(["取费行名族：%s（按体系分派，不按清单口径）" % family])
    rows.append(["工程量口径：%s；%s的定额价不在本表汇总。" % (qty_basis, QTY_BASIS_SINGLE)])
    return rows


# --------------------------------------------------------------------------- 组装


def _append(ws, rows: list[list]) -> None:
    for r in rows:
        ws.append(r)


def _copy_sheet_values(src_ws, dst_ws) -> None:
    for row in src_ws.iter_rows():
        for cell in row:
            if cell.value is not None:
                dst_ws.cell(row=cell.row, column=cell.column, value=cell.value)
    for key, dim in (src_ws.column_dimensions or {}).items():
        if dim.width:
            dst_ws.column_dimensions[key].width = dim.width


def build_pack(project, result, *, caliber: str | None, out_path, project_name: str = "",
               profession: str = "", status: str | None = None,
               qty_basis: str = QTY_BASIS_LIST,
               alt_calibers: list[dict] | None = None) -> dict:
    """出导出包（单文件多页 xlsx）。返回 dict：path/sheets/status/reason/gate/total_ok。

    - 门禁判「整份不许出」（gate['forbidden'] 非空）时抛 ``PermissionError``，不写半套件。
    - 其余情况一律落盘，抬头如实标；缺项件总造价写「缺源·不出数」。
    - `qty_basis`：本件金额的**工程量口径**（默认按清单量折算）。调用方若用 qty=1 组价，
      必须显式传 `QTY_BASIS_SINGLE`，不得把单条口径冒充成清单量口径。
    - `alt_calibers`：外部材料同时引用的另一套口径数（各自带标签写进「出表说明」）。
    """
    g = gate(project, result, caliber)
    if g["forbidden"]:
        raise PermissionError("不出件：%s（这张表里的数本身不成立）" % g["forbidden"])
    if status:
        # 调用方给了更具体的状态时，仅当它含「待核实」才覆盖（避免把待核实写成「可用」）
        if PENDING in str(status):
            g["status"] = str(status)
    assert_no_forbidden(g["status"], caliber, where="抬头状态")

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    wb = Workbook()
    wb.remove(wb.active)

    # 表-04：调 pricing_cli 原样生成后并进来（同一份格式、同一批门禁函数）
    with tempfile.TemporaryDirectory() as td:
        t04 = Path(td) / "t04.xlsx"
        write_table04(t04, result, project_name=project_name or project.name,
                      profession=profession, caliber=caliber, status=g["status"],
                      qty_caliber=qty_basis)
        src = load_workbook(t04)
        for name in src.sheetnames:
            _copy_sheet_values(src[name], wb.create_sheet(name if name == "表-04" else name))
        src.close()

    ws8 = wb.create_sheet("表-08")
    _append(ws8, _rows_t08(project, result, g, qty_basis))
    ws9 = wb.create_sheet("表-09")
    _append(ws9, _rows_t09(project, result, g))

    sheets = ["表-04", "表-08", "表-09"]
    r11 = _rows_t11(project, qty_basis)
    if r11:
        _append(wb.create_sheet("表-11"), r11)
        sheets.append("表-11")
    _append(wb.create_sheet("表-13"), _rows_t13(result, g, caliber, profession, qty_basis))
    sheets.append("表-13")

    # 结论页：把「能不能用这个总造价」写在一眼能看到的地方（与接口同一个 reason）
    ws_note = wb.create_sheet("出表说明")
    _labels, _fam = fee_vocabulary(result, profession)
    _append(ws_note, [
        ["项目", project_name or project.name],
        ["专业", profession],
        ["计价口径（清单标准）", str(caliber or "")],
        ["计价体系", str(getattr(result, "system_id", "") or "")],
        ["取费行名族", _fam],
    ] + caliber_rows(result, g, qty_basis=qty_basis, alt_calibers=alt_calibers) + [
        ["抬头状态", g["status"]],
        # 刻意不用「可用」二字：那是引擎 trust_level 的档位词（可用/可用·含已知偏差/受限/不可用），
        # 与本行的「能不能拿来出数」不是一件事。混用会让读者把「档位=可用」当成「总造价可信」。
        ["总造价能否采信", "能" if g["total_ok"] else "不能"],
        ["原因（与接口同一来源）", g["reason"] or "（无）"],
        ["门禁退出码", g["code"]],
        ["清单子目数 / 已取到价", "%d / %d" % (g["quota_count"], g["priced"])],
        # 02 §24.8（引擎 2026-11-20）：bill_rules 是清单层消费的规则表，不在取价路径里。
        # 出件若只写金额，读者会以为清单规则也参与过；这句是必要披露，不是免责话术。
        ["清单规则是否参与本次取价", "否 —— bill_rules 由清单层消费，本次取价只按体系选定额库与费用文件"],
        ["导出件是否含价",
         "否 —— 导出件为工程量清单方案，不含价（表-08 综合单价/合价全空）；"
         "行级明细在加密容器，本件金额无锚可对"
         if g.get("source_unpriced") else "是"],
        ["缺项说明", "缺项件不写 0.00，写「%s」；明细见「缺项」页（若有）" % MISSING],
    ])
    sheets.append("出表说明")

    assert_no_forbidden(g["status"], caliber, where="出表说明")
    # 口径标签不是说明页装饰：整份件逐行机检，任何「总造价/总价+金额」的行都必须带标签。
    _assert_workbook_labeled(wb)
    wb.save(out)
    wb.close()
    return {"path": str(out), "sheets": sheets, "status": g["status"],
            "reason": g["reason"], "gate": g, "total_ok": g["total_ok"]}
