# -*- coding: utf-8 -*-
"""编制闭环并行 CLI：import / price（不改、不替代 tools/cli.py）。

  python tools/pricing_cli.py import <输入.GBQ4|.xls|.xlsx> --out <工程.json>
  python tools/pricing_cli.py price <工程.json> --profession 建筑工程 --out <表-04.xlsx>

import 静默打开 .GBQ4 / .xls / .xlsx（不启动 GBQ4、Excel、LibreOffice）：
走 tools.import_.gbq_source.load_source_project 读表-08 清单；
若有合格表-09，默认再挂定额（可用 --no-attach-quotas 关闭；不编造定额）。
原生加密 .GBQ4 明确失败，不解密。没有表-08 时明确失败。
price 走 tools.engine.pricing.price_project，用 openpyxl 写出含表-04 的 xlsx。
金额一律 Decimal → str。2024 口径只标「待核实」，不写「审定」。
"""
from __future__ import annotations

import argparse
import json
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from openpyxl import Workbook

from tools.engine.errors import PricingError
from tools.engine.pricing import PriceResult, price_project
from tools.engine.system_registry import (
    UnknownSystemError,
    get_system,
    system_id_from_caliber,
)
from tools.import_.gbq_source import (
    GbqSourceError,
    attach_quotas_from_source,
    detect_caliber as detect_caliber_from_source,
    load_source_project,
)
from tools.model.project import BillItem, Project, QuotaItem, Section, Unit

SYSTEM_HELP = "合法 id：jx-2008-2004、jx-2013-2017、jx-2024-pending"

FEE_LABELS = {
    # jx-2008-2004：江西2004费用文件（工料法）的项次，名称照原文
    "A": "直接工程费",
    "A1": "其中：人工费",
    "B": "单价措施费",
    "B1": "其中：人工费",
    "C": "未计价材料",
    "D": "总价措施费",
    "D2": "其中：临时设施费",
    "D3": "其中：夜间施工等六项费",
    "E": "价差",
    "E1": "其中：人工价差",
    "F": "企业管理费",
    "G": "利润",
    "H": "规费",
    "I": "环保、文明、安全施工费",
    "J": "其他费",
    "K": "增值税（进项税额）",
    "L": "增值税（销项税额）",
    "M": "总造价",
    # jx-2013-2017 / jx-2024-pending
    "分部分项": "分部分项工程费",
    "措施": "措施项目费",
    "其他": "其他项目费",
    "规费": "规费",
    "税金": "税金（增值税）",
    "增值税": "增值税",
    "总造价": "总造价",
}

FEE_ORDER = {
    "jx-2008-2004": ("A", "A1", "B", "B1", "C", "D", "D2", "D3", "E", "E1",
                     "F", "G", "H", "I", "J", "K", "L", "M"),
    "jx-2013-2017": ("分部分项", "措施", "其他", "规费", "税金", "总造价"),
    "jx-2024-pending": ("分部分项", "措施", "其他", "增值税", "总造价"),
}


def _dec(value) -> Decimal:
    if value is None or value == "":
        return Decimal("0")
    return Decimal(str(value))


def is_2024_caliber(caliber: str | None) -> bool:
    if not caliber:
        return False
    return "2024" in str(caliber)


def detect_caliber(path: str) -> str | None:
    """只扫文件名与各表前 12 行；.xls / .xlsx 均可，不打开加密 GBQ4 工程体。"""
    return detect_caliber_from_source(path)


def project_to_dict(
    project: Project,
    *,
    caliber: str | None = None,
    status: str | None = None,
) -> dict:
    def quota_d(item: QuotaItem) -> dict:
        return {
            "no": item.no,
            "name": item.name,
            "unit": item.unit,
            "qty": str(item.qty),
            "price": str(item.price),
            "amount": str(item.amount),
        }

    def bill_d(item: BillItem) -> dict:
        return {
            "code": item.code,
            "name": item.name,
            "feature": item.feature,
            "unit": item.unit,
            "qty": str(item.qty),
            "price": str(item.price),
            "amount": str(item.amount),
            "quotas": [quota_d(q) for q in item.quotas],
        }

    payload: dict = {
        "name": project.name,
        "units": [
            {
                "name": unit.name,
                "sections": [
                    {"name": section.name, "bills": [bill_d(b) for b in section.bills]}
                    for section in unit.sections
                ],
            }
            for unit in project.units
        ],
    }
    system_id = project.system_id
    if system_id:
        payload["system_id"] = system_id
    if project.contract_type:
        payload["contract_type"] = project.contract_type
    if caliber:
        payload["caliber"] = caliber
    status = status if status is not None else project.status
    if status:
        payload["status"] = status
    return payload


def project_from_dict(data: dict) -> tuple[Project, str | None, str | None]:
    units: list[Unit] = []
    for unit_d in data.get("units") or []:
        sections: list[Section] = []
        for section_d in unit_d.get("sections") or []:
            bills: list[BillItem] = []
            for bill_d in section_d.get("bills") or []:
                bill = BillItem(
                    code=str(bill_d.get("code") or ""),
                    name=str(bill_d.get("name") or ""),
                    feature=str(bill_d.get("feature") or ""),
                    unit=str(bill_d.get("unit") or ""),
                    qty=_dec(bill_d.get("qty")),
                    price=_dec(bill_d.get("price")),
                    amount=_dec(bill_d.get("amount")),
                )
                for quota_d in bill_d.get("quotas") or []:
                    bill.quotas.append(
                        QuotaItem(
                            no=str(quota_d.get("no") or ""),
                            name=str(quota_d.get("name") or ""),
                            unit=str(quota_d.get("unit") or ""),
                            qty=_dec(quota_d.get("qty")),
                            price=_dec(quota_d.get("price")),
                            amount=_dec(quota_d.get("amount")),
                        )
                    )
                bills.append(bill)
            sections.append(Section(name=str(section_d.get("name") or ""), bills=bills))
        units.append(Unit(name=str(unit_d.get("name") or ""), sections=sections))
    caliber = data.get("caliber")
    status = data.get("status")
    system_id = data.get("system_id") or system_id_from_caliber(
        str(caliber) if caliber else None
    )
    contract_type = data.get("contract_type")
    status_s = str(status) if status else None
    if system_id == "jx-2024-pending":
        status_s = "待核实"
    project = Project(
        name=str(data.get("name") or ""),
        units=units,
        system_id=(str(system_id) if system_id else None),
        contract_type=(str(contract_type) if contract_type else None),
        status=status_s,
    )
    return project, (str(caliber) if caliber else None), status_s


def count_quotas(project: Project) -> int:
    return sum(
        len(bill.quotas)
        for unit in project.units
        for section in unit.sections
        for bill in section.bills
    )


def quota_priced_count(result: PriceResult, quota_count: int) -> int:
    """已取到价的定额条数 = 挂的条数 − 逐条记下的缺项条数。

    `PriceResult.missing` 是**逐条定额**记的（引擎在 `for quota in bill.quotas` 里 append），
    所以这个减法是可算的，不需要引擎再加字段。
    """
    return max(0, quota_count - len(result.missing))


def exit_code_for_price(result: PriceResult, quota_count: int) -> int:
    """判事实，不判状态名（Chief 2026-11-18 裁决）。

    「该体系取不到任何一条定额价」就是失败——与体系无关、与 status 叫什么无关：
    旧写法只认 `("缺定额价", "费率缺源")` 两个字符串，而 2024 的 status 是「待核实」，
    于是同一件事（挂 64 条、取到价 0 条）在 2013 退 1、在 2024 退 0。
    部分缺项仍返 0——缺项表本来就是给人看这个的。
    """
    if result.check() != 0:
        return 1
    if result.status in ("费率缺源", "体系混用"):
        return 1
    if list(getattr(result, "fee_missing", ()) or ()):
        # 组成项「没算」（引擎置 fee_missing）→ 不能出可用总造价。
        # **不用 total_complete() 当闸门**（Chief 2026-11-19 09:58 裁决）：
        # 市政/园林那三项在费用程序里有行、源件 rate/base 本来就是空的（不是缺源），
        # 按 0 计并带背书即可；把它们当缺源会把「源件空行」说成「我们的缺口」。
        return 1
    if quota_priced_count(result, quota_count) <= 0:
        return 1
    return 0


def format_price_report(result: PriceResult) -> str:
    lines = [
        f"体系={result.system_id}",
        f"状态={result.status}",
        f"总造价={result.total()}",
        f"check={result.check()}",
        f"费率来源={result.rate_source}",
    ]
    if result.missing:
        # 缺项不逐条刷屏（Chief 2026-11-18）：64 条全打会把失败原因挤到看不见的地方。
        lines.append("缺项=%d" % len(result.missing))
        for bill_code, quota_no, reason in result.missing[:10]:
            lines.append("%s %s %s" % (bill_code, quota_no, reason))
        if len(result.missing) > 10:
            lines.append("（其余 %d 条见件内「缺项」页）" % (len(result.missing) - 10))
    if result.missing_items:
        # 背书（Chief 2026-11-19 09:58）：这些费项在费用程序里有行、源件 rate/base 为空 → 按 0 计；
        # 不是「我们取不到」，所以措辞不许写「缺源」。
        lines.append("按0计（程序行在、源行 rate/base 为空）=" + "、".join(result.missing_items))
    if result.fee_missing:
        lines.append("无源费项=" + "、".join(sorted(result.fee_missing)))
    if result.zero_assumed:
        lines.append("公式取0的变量=" + "、".join(result.zero_assumed))
    # 跨库取价：映射库≠命中库，金额照出但必须披露（同表-04 抬头那句，同一来源）
    if hasattr(result, "cross_lib_note") and result.cross_lib_note():
        lines.append("跨库取价=" + result.cross_lib_note())
    if hasattr(result, "trust_level") and result.trust_level():
        lines.append("金额可信度=" + result.trust_level())
    if hasattr(result, "tax_note") and result.tax_note():
        lines.append("税务披露=" + result.tax_note())
    if price_diff_note(result):
        lines.append("价差口径=" + price_diff_note(result))
    return "\n".join(lines)


def write_table04(
    path: Path,
    result: PriceResult,
    *,
    project_name: str,
    profession: str,
    caliber: str | None,
    status: str | None,
    qty_caliber: str | None = None,
) -> None:
    """表-04：表头写明体系 id、清单标准、定额序列、费用文件与状态（2024 必带「待核实」）。"""
    system = get_system(result.system_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    ws = wb.active
    ws.title = "表-04"
    # 状态单元格：调用方给的字符串优先（可能是「待核实（该体系未取到任何定额价）」这类带原因的写法），
    # 只有调用方没给、而口径是 2024 时才落回「待核实」。
    # 原写法 `"待核实" if (status or is_2024_caliber(caliber)) else result.status` 会把调用方
    # 写好的整串覆盖成两个字，2026-11-18 实测：退 1 的 2024 件里抬头只说「待核实」，看不出为什么失败。
    if status and "待核实" in str(status):
        cell_status = str(status)
    elif is_2024_caliber(caliber):
        cell_status = "待核实"
    else:
        cell_status = str(status or result.status)
    header = [
        ("工程名称", project_name),
        ("专业", profession),
        ("计价体系", result.system_id),
        ("清单标准", system.bill_standard),
        ("定额序列", system.quota_series or "（空：该体系尚无定额序列）"),
        ("费用文件", system.fee_schedule),
        ("费率来源", result.rate_source),
        ("状态", cell_status),
    ]
    # 跨库取价必须说出来（Chief 2026-11-19）：映射库≠命中库时是「别的专业的价顶上来了」，
    # 属于禁止跨套借价要防的形态，只能披露、不能静默。没有命中就不加这一行（免成噪声）。
    _cross = result.cross_lib_note() if hasattr(result, "cross_lib_note") else ""
    if _cross:
        header.append(("跨库取价", _cross))
    # 金额可信度（Chief 2026-11-19 三级取最低，引擎侧 `trust_level()`）：
    # 抬头的「状态」说的是这次组价走完没走完，**可信度是另一件事**——
    # 今天三例（园林/市政/建筑）都能出件，但金额一级都不成立。分开写，别让「可用」冒充「可信」。
    _trust = result.trust_level() if hasattr(result, "trust_level") else ""
    if _trust:
        header.append(("金额可信度", _trust))
    # 进项税额披露：K1/K2 从未回填 ⇒ M 结构性偏高，税率盘上无出处 → 披露不填数。
    _tax = result.tax_note() if hasattr(result, "tax_note") else ""
    if _tax:
        # 税务披露里带「总造价真实区间 [下限, 上限]」——那个区间是本件工程量口径下的数，
        # 不标口径就会与另一套（单条/按件）的区间混在一起（T-20261122-003）。
        if qty_caliber:
            _tax = "%s（区间口径：%s）" % (_tax, qty_caliber)
        header.append(("税务披露", _tax))
    _diff = price_diff_note(result)
    if _diff:
        header.append(("价差口径", _diff))
    if caliber:
        header.insert(3, ("口径", caliber))
    # 工程量口径（T-20261122-003）：清单标准口径（caliber）说的是「用哪套清单/定额」，
    # 这里说的是「金额按哪种量算」。不传就不加行（CLI 既有出件不变）；
    # 导出包等会同时引用两套数的地方必须传，否则「总造价」缺量纲（按清单量折算 vs 单条/按件）。
    if qty_caliber:
        header.append(("工程量口径", qty_caliber))
    for i, (label, value) in enumerate(header, start=1):
        ws.cell(i, 1, label)
        ws.cell(i, 2, str(value))
    row = len(header) + 2
    ws.cell(row, 1, "费用代号")
    ws.cell(row, 2, "名称")
    ws.cell(row, 3, "金额")
    row += 1
    # 行名与行序取**该体系费用文件原文**（引擎随结果带出 fee_labels/fee_order）；
    # 取不到才回落 CLI 里那张表。根因（2026-11-19）：FEE_LABELS 是照「建筑族·一般计税」
    # 那一份文件写死的，44 个「专业×计税」组合里 35 个原文名与它不同（市政 I/J/L 等），
    # 早先表-04 会把市政的行名印成建筑族的名字。2008 分支带得出；2013/2024 留空＝回落。
    labels = result.fee_labels or FEE_LABELS
    order = result.fee_order or FEE_ORDER.get(result.system_id, tuple(result.fee))
    for key in order:
        if key not in result.fee:
            continue
        ws.cell(row, 1, key)
        lab = labels.get(key, key)
        if qty_caliber and (str(key) in ("M", "总造价") or "总造价" in str(lab)):
            lab = "%s（%s）" % (lab, qty_caliber)
        ws.cell(row, 2, lab)
        # 无源费项写「缺源·不出数」：表内每个 0.00 都要能回答
        # 「它是算出来的 0，还是没算」。答不出就不能写 0.00（2026-11-18）。
        if key in result.fee_missing:
            ws.cell(row, 3, "缺源·不出数")
        else:
            ws.cell(row, 3, str(result.fee[key]))
        row += 1
    if result.missing:
        ws_m = wb.create_sheet("缺项")
        ws_m["A1"] = "清单编号"
        ws_m["B1"] = "定额编号"
        ws_m["C1"] = "原因"
        for i, (bill_code, quota_no, reason) in enumerate(result.missing, start=2):
            ws_m.cell(i, 1, bill_code)
            ws_m.cell(i, 2, quota_no)
            ws_m.cell(i, 3, reason)
    if result.missing_items or result.zero_assumed:
        ws_w = wb.create_sheet("未计取")
        ws_w["A1"] = "类别"
        ws_w["B1"] = "项目"
        i = 2
        for name in result.missing_items:
            # Chief 2026-11-19 09:58 裁决 + 探针（tools\real\probe_fee_rate_three_items*.py）：
            # 市政/园林的「其他组织措施项目费／工程排污费、其他规费」在费用程序里有行，
            # 但源件该行 rate 与 base 都是空的 → 按 0 计，**不是我们的缺源**。
            ws_w.cell(i, 1, "按 0 计（程序行在、源行 rate/base 为空）")
            ws_w.cell(i, 2, name)
            i += 1
        for name in result.zero_assumed:
            ws_w.cell(i, 1, "公式取0的变量")
            ws_w.cell(i, 2, name)
            i += 1
    wb.save(path)
    wb.close()


def cmd_import(args: argparse.Namespace) -> int:
    src = Path(args.xlsx)
    if not src.exists():
        print(f"找不到工作簿：{src}", file=sys.stderr)
        return 1
    try:
        project = load_source_project(str(src))
    except (GbqSourceError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    if args.attach_quotas:
        attach_quotas_from_source(project, str(src))
    caliber = detect_caliber(str(src))
    system_id = args.system or system_id_from_caliber(caliber)
    if args.system:
        try:
            get_system(args.system)
        except UnknownSystemError as exc:
            print(str(exc), file=sys.stderr)
            return 1
        system_id = args.system
    if system_id == "jx-2024-pending" or is_2024_caliber(caliber):
        status = "待核实"
    else:
        status = None
    project.system_id = system_id
    project.status = status
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    payload = project_to_dict(project, caliber=caliber, status=status)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    if not system_id:
        print("未绑定体系，price 前必须指定 --system。%s" % SYSTEM_HELP, file=sys.stderr)
    return 0


def artifact_forbidden(result: PriceResult, quota_count: int = 0) -> str | None:
    """这张表能不能落盘？不能则返回原因（2026-11-18 加，11-19 补一条）。

    区分两种失败，不混成一个：
      · 数本身不成立（恒等式不闭合、费率缺源、体系混用）→ **不落表**：
        落下去了就是「半套假报表」——件里的数错，却和一次成功组价长得一模一样。
      · **算了但组成项没齐**（费率部分缺源，件里是一串具体的数、整体偏低）→ 也不落表：
        这种最容易被当成可用结论（实证：园林 6.10 vs 3 个费项无源）。
      · 没有可算的东西（清单全部未组价，status=缺定额价）→ 表照落但抬头如实标状态：
        此时每个数都是「没算」而不是「算错」，缺项页要留给人看。
    """
    if result.check() != 0:
        return "恒等式不闭合（check=%s）" % result.check()
    if result.status in ("费率缺源", "体系混用"):
        return "状态=%s" % result.status
    # 注意：**不把 `missing_items` 当禁出条件**（Chief 2026-11-19 09:58 裁决）。
    # 市政/园林那三项在费用程序里有行、源件 rate/base 本来就是空的，按 0 计并带背书即可；
    # 拿它当「缺源」会把源件的空行说成我们的缺口（会把该出件的族一律拒掉）。
    return None


def failure_reasons(result: PriceResult, quota_count: int) -> list[str]:
    """退出 1 时必须给得出原因；只说「失败」的报错等于没报错。"""
    reasons: list[str] = []
    priced = quota_priced_count(result, quota_count)
    if quota_count <= 0:
        reasons.append("没有定额可组价（清单未挂定额）：不能把 0 当成组价成功")
    elif priced <= 0:
        reasons.append(
            "该体系取不到任何一条定额价（挂 %d 条、取到价 0 条）：缺源记 missing、"
            "不退回其它体系或旧定额" % quota_count)
    if result.check() != 0:
        reasons.append("恒等式不闭合：check=%s" % result.check())
    if not _total_complete(result):
        reasons.append("总造价不是全部组成项之和（total_complete=False）")
    if result.status in ("缺定额价", "费率缺源", "体系混用"):
        reasons.append("状态=%s" % result.status)
    if result.missing:
        reasons.append("缺项 %d 条" % len(result.missing))
    if result.missing_items:
        reasons.append("按0计（源件空行，不是缺源）：" + "、".join(result.missing_items))
    return reasons


def print_failure(result: PriceResult, reasons: list[str], *, rest_tail: str) -> None:
    """失败依据与「说明」分开打印，缺项不逐条刷屏（Chief 2026-11-18）。

    · `原因=` 是**失败依据**（为什么退 1）；
    · `说明=` 是 `result.note`——费用定额出处、口径提示这类**描述**，
      原来混在同一列里，读起来像失败原因（如「2017 费用定额 T01–T04；基数 …」）。
    """
    for line in reasons:
        print("原因=" + line, file=sys.stderr)
    if result.note:
        print("说明=" + result.note, file=sys.stderr)
    if result.missing:
        for item in result.missing[:10]:
            print("  缺项 %s %s %s" % item, file=sys.stderr)
        rest = len(result.missing) - 10
        if rest > 0:
            print("  （其余 %d 条%s）" % (rest, rest_tail), file=sys.stderr)


# 体系级失败的**四种病因**各一条尾巴（外援 D3，2026-11-19）：
# 原来一句「未出表：混体系或费率缺源的数不能落成报表」同时盖三种病——最要命的是
# **专业没有定额库映射**被归成「费率缺口」，界面据此会去补费率数据，而真正缺的是一条映射键。
ERROR_TAILS = {
    "unmapped": ("专业无映射",
                 "该专业还没有定额库映射（PROFESSION_LIB 无此键）——补费率数据补不出价，要补映射键"),
    "mixed": ("体系混用",
              "清单/定额/费用不是一套合法组合——先修取费程序或绑定；这张表拿去对账就是跨口径"),
    "rates": ("费率缺源",
              "费率文件缺少该专业——补文件后重跑；与专业映射无关"),
    "unknown": ("体系未登记",
                "system_id 不在登记表——先确认体系 id，不要自造第四个"),
}

# 引擎 2026-11-19 给的机判标签（`pricing.cause_of(exc)`）→ 本文件的四种病因。
# 用标签而不是中文串：改文案时判据不会静默失效。
_CAUSE_KIND = {
    "unmapped_profession": "unmapped",
    "mixed_system": "mixed",
    "rate_missing": "rates",
    "unknown_system": "unknown",
    "fee_program": "rates",        # 引擎兜底标签：取费程序自身的问题，归费率缺源
}


# 价差口径披露（Chief 2026-11-19）。**只在引擎还没做价差接线时生效**：
# 引擎一旦给出 `price_diff_note()`，出件层优先用它，这段自动让位。
# 为什么要有它：`M` 是定额基价口径，和真实报价之间还差一整段价差链路（人工可全局×2.5532、
# 材料须逐项、机械部分且有个别反向），不写清就会被人拿去和真价相减当误差。
PRICE_DIFF_FALLBACK = ("未接入价差：本表为定额基价口径，未含材料/机械市场价差；"
                       "与真实报价不可直接比较")


def price_diff_note(result: PriceResult) -> str:
    """价差披露：引擎有就照抄，没有才用界面侧的临时口径（无内容返回空串）。"""
    fn = getattr(result, "price_diff_note", None)
    if callable(fn):
        return str(fn() or "")
    if getattr(result, "system_id", "") == "jx-2008-2004":
        return PRICE_DIFF_FALLBACK
    return ""


def _total_complete(result: PriceResult) -> bool:
    """总造价是否等于**全部组成项之和**（判事实，不判状态名）。

    引擎 2026-11-19 给了 `PriceResult.total_complete()`：`missing_items` 或 `fee_missing` 非空 → False。
    「定额号查不到」（`missing`）不参与——那是缺定额，与「组成项齐不齐」两件事。
    旧版结果对象没有这个方法时按同一事实自己判。
    """
    fn = getattr(result, "total_complete", None)
    if callable(fn):
        return bool(fn())
    return not (list(getattr(result, "missing_items", ()) or ())
                or set(getattr(result, "fee_missing", ()) or ()))


def classify_program_error(exc: Exception, profession: str, system_id: str) -> str:
    """把体系级异常归成四种病因之一。

    **只读引擎的机判标签 `cause_of(exc)`**（引擎 2026-11-19）：
    早先第一段用「专业在不在 PROFESSION_LIB 键里」判事实，别名表接上之后就漏了
    （`园林工程` 不在键里、但经别名有库），会把「费率缺源」误归成「无映射」——
    又回到「判据拿到的那次命中不是它以为的对象」。
    标签拿不到（引擎旧版/异常在引擎外抛）才按费率缺源处理，不去猜中文。
    """
    try:
        from tools.engine.pricing import cause_of
        return _CAUSE_KIND.get(str(cause_of(exc)), "rates")
    except Exception:
        return "rates"


def _labor_price_arg(mode: str):
    """`--labor-price` → `price_project(labor_price=…)` 的入参。

    `off`（默认）：不传 → 纯定额价口径，M 与既有基线一致；
    `series`：按定额库两套汇率（引擎 `LABOR_PRICE_SERIES`：tj2005 23.5→60、zs2005 33.5→73）。
    **默认关**是因为一开 M 就变（人工部分改成市场价），基准与对账都得先跟着重设；
    开关在这里，谁要开就是一次显式动作，不会静默改掉所有人的数。
    """
    if mode != "series":
        return None
    try:
        from tools.engine.pricing import LABOR_PRICE_SERIES
        return LABOR_PRICE_SERIES
    except Exception:
        return None


def cmd_price(args: argparse.Namespace) -> int:
    src = Path(args.json_path)
    if not src.exists():
        print(f"找不到工程 JSON：{src}", file=sys.stderr)
        return 1
    data = json.loads(src.read_text(encoding="utf-8"))
    project, caliber, status = project_from_dict(data)
    if args.system and project.system_id and args.system != project.system_id:
        print(
            "--system %s 与 JSON 中的 system_id %s 不一致，不覆盖、不混算。"
            % (args.system, project.system_id),
            file=sys.stderr,
        )
        return 1
    system_id = project.system_id or args.system
    if not system_id:
        print("未绑定体系，price 前必须指定 --system。%s" % SYSTEM_HELP, file=sys.stderr)
        return 1
    try:
        get_system(system_id)
    except UnknownSystemError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    project.system_id = system_id
    if system_id == "jx-2024-pending" or is_2024_caliber(caliber):
        status = "待核实"
        project.status = "待核实"
    try:
        result = price_project(project, system_id=system_id, profession=args.profession,
                               labor_price=_labor_price_arg(args.labor_price))
    except PricingError as exc:
        # 体系级错误：引擎直接抛。CLI 必须转成人能读的原因 + rc=1，
        # 不吐 Python 栈（栈只进日志），也不写半套表——写出来的会被当成那次组价的结论。
        # **只接 `PricingError` 一处**（Chief 2026-11-19）：`FeeProgramError`／`MixedSystemError`／
        # `UnknownSystemError`／`RateMissingError` 现在都挂在它下面，以后新增错误类型也不必再通知调用方。
        # 早先写成 `except (FeeProgramError, MixedSystemError)` 是因为 `MixedSystemError` 那时继承
        # 的是 ValueError、不是 FeeProgramError —— 「记得接两个基类」正是会漏的那种写法。
        # 尾巴按**病因**分开（外援 D3）：四种病不许同一句话。
        kind = classify_program_error(exc, args.profession, system_id)
        label, tail = ERROR_TAILS[kind]
        print("体系级错误（%s｜%s｜专业=%s）：%s" % (system_id, label, args.profession, exc),
              file=sys.stderr)
        print("未出表：%s —— %s。" % (label, tail), file=sys.stderr)
        return 1

    # 先定退出码与原因，再决定这张表能不能落（2026-11-18：原先无条件先落表）
    quota_count = count_quotas(project)
    code = exit_code_for_price(result, quota_count)
    reasons = failure_reasons(result, quota_count)
    forbidden = artifact_forbidden(result, quota_count)
    if code != 0 and forbidden:
        print_failure(result, reasons, rest_tail="未出件，不逐条展开")
        print("未出表：%s。这张表里的数本身不成立，落盘会被当成一次成功组价。" % forbidden,
              file=sys.stderr)
        return 1

    # 退出 1 时抬头必须如实：rc=1 而抬头写「可用」= 让一次失败看起来像成功组价。
    # （2026-11-18 实测：无定额、以及 2024「整个体系取不到价」两种都会命中这里）
    # 同一条分支里**务必给 header_status 赋一个具体值**：上一版在「已经说清」那支忘了赋值，
    # header_status 留着 None，于是 stderr 打「抬头状态=None」而件里是「缺定额价」——
    # 同一个东西两个值（Chief 2026-11-18 实测抓到的第二处）。
    header_status = status
    if code != 0 and quota_priced_count(result, quota_count) <= 0:
        if quota_count <= 0:
            header_status = "无可组价定额（清单未挂定额）"
        else:
            # 同一件事同一措辞：2013 与 2024 都带原因，不许两种形态
            header_status = "%s（该体系未取到任何定额价）" % (status or result.status)

    write_table04(
        Path(args.out),
        result,
        project_name=project.name,
        profession=args.profession,
        caliber=caliber,
        status=header_status,
    )
    print(format_price_report(result), flush=True)
    if code != 0:
        # 走到这里只剩「缺定额价 / 无可组价定额」这一种：每个数是「没算」不是「算错」，
        # 表照落、抬头如实标，但 rc 必须非 0，且原因必须写在 stderr 上
        # （2026-11-17 前这里对缺定额价是静默的）。
        print_failure(result, reasons, rest_tail="见件内「缺项」页")
        # 这句话必须取**件里那个值**（header_status），不能另算一份：另算就是第二个真相
        print("未出可用的总造价：表-04 抬头状态=%s（缺项明细见「缺项」页）。"
              % header_status, file=sys.stderr)
    return code


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="编制闭环并行 CLI（import / price）")
    sub = parser.add_subparsers(dest="command", required=True)

    p_import = sub.add_parser("import", help="广联达表-08 .GBQ4/.xls/.xlsx → Project JSON")
    p_import.add_argument("xlsx", help="源工程文件路径（.GBQ4 / .xls / .xlsx）")
    p_import.add_argument("--out", required=True, help="输出 JSON 路径")
    p_import.add_argument(
        "--attach-quotas",
        dest="attach_quotas",
        action="store_true",
        default=True,
        help="若源文件含合格表-09，则把定额配对挂到对应清单（默认开启）",
    )
    p_import.add_argument(
        "--no-attach-quotas",
        dest="attach_quotas",
        action="store_false",
        help="导入时不挂表-09 定额配对",
    )
    p_import.add_argument(
        "--system",
        default=None,
        choices=("jx-2008-2004", "jx-2013-2017", "jx-2024-pending"),
        help="绑定计价体系；未传且无法唯一判定时，JSON 不写 system_id",
    )
    p_import.set_defaults(func=cmd_import)

    p_price = sub.add_parser(
        "price", help="Project JSON → 含表-04 的计价 xlsx",
        description=("按计价体系组价并出表-04。报告里的 `quotas` / 「缺项=N」计的是"
                     "**挂接行数**（不去重，口径名 quota_links）；"
                     "表-09 导出侧那个数叫 quota_kinds（定额编号种类·去重）。"
                     "同一份样本 53 vs 64 就是这个差别，不是两个来源对不上"
                     "（Chief 2026-11-19 裁决：字段名暂不改，只在帮助文本注明）。"))
    p_price.add_argument("json_path", help="工程 JSON 路径")
    p_price.add_argument("--profession", default="建筑工程", help="专业（默认建筑工程）")
    p_price.add_argument(
        "--labor-price", default="off", choices=("off", "series"),
        help=("人工价差：off=纯定额价口径（默认，与既有基线一致）｜"
              "series=按定额库两套汇率换市场人工价（tj2005 23.5→60、zs2005 33.5→73），"
              "M 会随之变化，对账须同步重设"))
    p_price.add_argument("--out", required=True, help="输出 xlsx 路径")
    p_price.add_argument(
        "--system",
        default=None,
        choices=("jx-2008-2004", "jx-2013-2017", "jx-2024-pending"),
        help="组价所用体系；须与 JSON 中的 system_id 一致",
    )
    p_price.set_defaults(func=cmd_price)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
