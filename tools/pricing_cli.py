# -*- coding: utf-8 -*-
"""编制闭环并行 CLI：import / price（不改、不替代 tools/cli.py）。

  python tools/pricing_cli.py import <xlsx> --out out/projects/<名>.json
  python tools/pricing_cli.py price <json> --profession 建筑工程 --out out/reports/<名>.xlsx

import 走 tools.import_.gccp_xlsx.load_workbook_project；
若工作簿含表-09，默认再走 tools.engine.attach_quotas.attach_from_workbook
把定额含量挂到对应清单（可用 --no-attach-quotas 关闭；不编造定额）。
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

from tools.engine.attach_quotas import attach_from_workbook
from tools.engine.pricing import PriceResult, price_project
from tools.import_.gccp_xlsx import load_workbook_project
from tools.model.project import BillItem, Project, QuotaItem, Section, Unit

FEE_LABELS = {
    "A": "人工费",
    "B": "材料费",
    "C": "机械费",
    "E1": "安全文明施工费与临时设施费",
    "E2": "其他总价措施费",
    "E": "措施费合计",
    "F": "企业管理费与附加税",
    "G": "利润",
    "H": "规费",
    "J": "税金",
    "K": "工程造价合计",
}
FEE_ORDER = ("A", "B", "C", "E1", "E2", "E", "F", "G", "H", "J", "K")

_CALIBER_2024_MARKERS = (
    "2024计价",
    "2024版清单",
    "2024清单计价",
    "2024口径",
    "GB/T 50500-2024",
    "GB 50500-2024",
)


def _dec(value) -> Decimal:
    if value is None or value == "":
        return Decimal("0")
    return Decimal(str(value))


def is_2024_caliber(caliber: str | None) -> bool:
    if not caliber:
        return False
    return "2024" in str(caliber)


def detect_caliber(path: str) -> str | None:
    """只扫文件名与各表前 12 行，避免把整本工作簿读进来。"""
    from openpyxl import load_workbook

    bits = [Path(path).name]
    wb = load_workbook(path, data_only=True, read_only=True)
    try:
        for ws in wb.worksheets:
            bits.append(ws.title or "")
            for row in ws.iter_rows(min_row=1, max_row=min(12, ws.max_row or 1), values_only=True):
                for value in row:
                    if value is not None:
                        bits.append(str(value))
    finally:
        wb.close()
    blob = "\n".join(bits)
    if any(marker in blob for marker in _CALIBER_2024_MARKERS):
        return "2024"
    if "2024" in blob and ("计价规范" in blob or "清单计价" in blob):
        return "2024"
    return None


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
    if caliber:
        payload["caliber"] = caliber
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
    project = Project(name=str(data.get("name") or ""), units=units)
    caliber = data.get("caliber")
    status = data.get("status")
    return project, (str(caliber) if caliber else None), (str(status) if status else None)


def count_quotas(project: Project) -> int:
    return sum(
        len(bill.quotas)
        for unit in project.units
        for section in unit.sections
        for bill in section.bills
    )


def exit_code_for_price(result: PriceResult, quota_count: int) -> int:
    """无定额可组价或恒等式不闭合时返回非 0；不编造定额。"""
    if quota_count <= 0:
        return 1
    if result.check() != 0:
        return 1
    return 0


def format_price_report(result: PriceResult) -> str:
    lines = [f"K={result.fee['K']}", f"check={result.check()}"]
    if result.missing:
        lines.append(f"缺项={len(result.missing)}")
        for bill_code, quota_no in result.missing:
            lines.append(f"{bill_code} {quota_no}")
    return "\n".join(lines)


def write_table04(
    path: Path,
    result: PriceResult,
    *,
    project_name: str,
    profession: str,
    caliber: str | None,
    status: str | None,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    ws = wb.active
    ws.title = "表-04"
    ws["A1"] = "工程名称"
    ws["B1"] = project_name
    ws["A2"] = "专业"
    ws["B2"] = profession
    if caliber:
        ws["A3"] = "口径"
        ws["B3"] = caliber
    ws["A5"] = "费用代号"
    ws["B5"] = "名称"
    ws["C5"] = "金额"
    row = 6
    for key in FEE_ORDER:
        ws.cell(row, 1, key)
        ws.cell(row, 2, FEE_LABELS[key])
        ws.cell(row, 3, str(result.fee[key]))
        row += 1
    # 2024 口径只落「待核实」，全表不写「审定」。
    if status or is_2024_caliber(caliber):
        ws.cell(row + 1, 1, "状态")
        ws.cell(row + 1, 2, "待核实")
    if result.missing:
        ws_m = wb.create_sheet("缺项")
        ws_m["A1"] = "清单编号"
        ws_m["B1"] = "定额编号"
        for i, (bill_code, quota_no) in enumerate(result.missing, start=2):
            ws_m.cell(i, 1, bill_code)
            ws_m.cell(i, 2, quota_no)
    wb.save(path)
    wb.close()


def cmd_import(args: argparse.Namespace) -> int:
    src = Path(args.xlsx)
    if not src.exists():
        print(f"找不到工作簿：{src}", file=sys.stderr)
        return 1
    project = load_workbook_project(str(src))
    if args.attach_quotas:
        attach_from_workbook(project, str(src))
    caliber = detect_caliber(str(src))
    status = "待核实" if is_2024_caliber(caliber) else None
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    payload = project_to_dict(project, caliber=caliber, status=status)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


def cmd_price(args: argparse.Namespace) -> int:
    src = Path(args.json_path)
    if not src.exists():
        print(f"找不到工程 JSON：{src}", file=sys.stderr)
        return 1
    data = json.loads(src.read_text(encoding="utf-8"))
    project, caliber, status = project_from_dict(data)
    if is_2024_caliber(caliber):
        status = "待核实"
    result = price_project(project, profession=args.profession)
    write_table04(
        Path(args.out),
        result,
        project_name=project.name,
        profession=args.profession,
        caliber=caliber,
        status=status,
    )
    print(format_price_report(result), flush=True)
    quota_count = count_quotas(project)
    code = exit_code_for_price(result, quota_count)
    if code != 0:
        if quota_count <= 0:
            print("没有定额可组价，不能把 K=0 当成成功。", file=sys.stderr)
        elif result.check() != 0:
            print(f"恒等式不闭合：check={result.check()}", file=sys.stderr)
    return code


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="编制闭环并行 CLI（import / price）")
    sub = parser.add_subparsers(dest="command", required=True)

    p_import = sub.add_parser("import", help="广联达表-08 xlsx → Project JSON")
    p_import.add_argument("xlsx", help="源工作簿路径")
    p_import.add_argument("--out", required=True, help="输出 JSON 路径")
    p_import.add_argument(
        "--attach-quotas",
        dest="attach_quotas",
        action="store_true",
        default=True,
        help="若工作簿含表-09，则把定额配对挂到对应清单（默认开启）",
    )
    p_import.add_argument(
        "--no-attach-quotas",
        dest="attach_quotas",
        action="store_false",
        help="导入时不挂表-09 定额配对",
    )
    p_import.set_defaults(func=cmd_import)

    p_price = sub.add_parser("price", help="Project JSON → 含表-04 的计价 xlsx")
    p_price.add_argument("json_path", help="工程 JSON 路径")
    p_price.add_argument("--profession", default="建筑工程", help="专业（默认建筑工程）")
    p_price.add_argument("--out", required=True, help="输出 xlsx 路径")
    p_price.set_defaults(func=cmd_price)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
