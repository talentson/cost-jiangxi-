# -*- coding: utf-8 -*-
"""材料询价单：把待询价材料导成一页纸，可直接发供应商回填。

格式（单页 A4 纵向）：
  表头：项目名称 / 询价日期 / 报价有效期 / 联系人
  表格：序号｜材料名称｜规格型号｜单位｜预估年用量｜含税报价｜税率%｜产地/品牌｜备注
  表尾：报价方（盖章）／日期／说明
"""
from __future__ import annotations

import importlib.util
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(HERE)), "out"))
OUT = os.path.join(ROOT, "造价资料采集-江西", "00_清单", "材料询价单.xlsx")


def gather(limit_codes: int = 300) -> list:
    sp = importlib.util.spec_from_file_location("pm", os.path.join(HERE, "pending_materials.py"))
    pm = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(pm)
    rows = pm.collect(limit_codes)["明细"]
    # 「其他材料费」这类按费率/系数计的项不列入询价单
    return [x for x in rows if "不单独询价" not in str(x.get("建议") or "")]


def _split_spec(name: str) -> tuple[str, str]:
    """把「低碳钢焊条 J422 φ3.2」拆成 (低碳钢焊条, J422 φ3.2)。"""
    import re
    t = str(name or "")
    m = re.match(r"^([^\s（(]+(?:\s*\([^)]*\))?)\s+(.*)$", t)
    if m and len(m.group(2)) <= 24:
        return m.group(1).strip(), m.group(2).strip()
    return t, ""


def split_by_book(rows: list, limit_codes: int = 300) -> dict:
    """按专业册拆分待询价材料（同一材料可能出现在多册）。"""
    import sqlite3
    qdb = os.path.join(ROOT, "sjms_quota.sqlite")
    out: dict = {}
    if not os.path.isfile(qdb):
        return {"全部": rows}
    con = sqlite3.connect(f"file:{qdb}?mode=ro", uri=True)
    try:
        for x in rows:
            books = [r[0] for r in con.execute(
                "SELECT DISTINCT 册 FROM quota_consum_full WHERE 人材机名称=? AND 册 LIKE '%2017%' "
                "LIMIT 3", (x["材料"],))]
            for b in books or ["未分类"]:
                # 分组名取专业关键词，形如「房屋建筑与装饰(2017)」
                key = "未分类"
                for kw in ("房屋建筑与装饰", "市政工程", "通用安装", "仿古建筑", "园林绿化",
                           "轨道交通", "人民防空", "房屋修缮", "安装工程"):
                    if kw in b:
                        key = kw + ("(2017)" if "2017" in b else "")
                        break
                out.setdefault(key, []).append(x)
    finally:
        con.close()
    return out


def export_multi(groups: dict, path: str = OUT, project: str = "") -> str:
    """一批询价单（每次最多 5 个专业册），每册一个 sheet。"""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, Side
    wb = Workbook()
    wb.remove(wb.active)
    for name, rows in list(groups.items())[:5]:
        ws = wb.create_sheet(str(name)[:28] or "未分类")
        thin = Side(style="thin", color="999999")
        border = Border(left=thin, right=thin, top=thin, bottom=thin)
        ws["A1"] = "材 料 询 价 单（%s）" % name
        ws["A1"].font = Font(name="黑体", size=14, bold=True)
        ws["A1"].alignment = Alignment(horizontal="center", vertical="center")
        ws.merge_cells("A1:I1")
        ws.row_dimensions[1].height = 26
        ws["A2"] = "项目名称：%s" % (project or "（填写）")
        ws["A2"].font = Font(name="宋体", size=10)
        ws.merge_cells("A2:I2")
        headers = ["序号", "材料名称", "规格型号", "单位", "涉及子目",
                   "含税报价(元)", "税率%", "产地/品牌", "备注"]
        widths = [6, 22, 20, 8, 10, 14, 8, 16, 12]
        for i, (h, w) in enumerate(zip(headers, widths), start=1):
            c = ws.cell(row=3, column=i, value=h)
            c.font = Font(name="宋体", size=10, bold=True)
            c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            c.border = border
            ws.column_dimensions[c.column_letter].width = w
        r = 4
        for idx, x in enumerate(rows, start=1):
            nm, spec = _split_spec(x["材料"])
            for ci, v in enumerate([idx, nm, spec, x["单位"], x.get("涉及子目数"),
                                    "", "12.75", "", ""], start=1):
                c = ws.cell(row=r, column=ci, value=v)
                c.font = Font(name="宋体", size=10)
                c.border = border
                c.alignment = Alignment(horizontal="center" if ci not in (2, 3) else "left",
                                        vertical="center", wrap_text=True)
            r += 1
        ws.page_setup.orientation = "portrait"
        ws.page_setup.paperSize = ws.PAPERSIZE_A4
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.print_title_rows = "3:3"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    wb.save(path)
    return path


def export(rows: list, path: str = OUT, project: str = "") -> str:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, Side
    wb = Workbook()
    ws = wb.active
    ws.title = "材料询价单"

    thin = Side(style="thin", color="999999")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    ws["A1"] = "材 料 询 价 单"
    ws["A1"].font = Font(name="黑体", size=16, bold=True)
    ws["A1"].alignment = Alignment(horizontal="center", vertical="center")
    ws.merge_cells("A1:I1")
    ws.row_dimensions[1].height = 30

    ws["A2"] = "项目名称：%s" % (project or "（填写）")
    ws["A2"].font = Font(name="宋体", size=10)
    ws.merge_cells("A2:E2")
    ws["F2"] = "询价日期：____年__月__日"
    ws["F2"].font = Font(name="宋体", size=10)
    ws.merge_cells("F2:I2")

    headers = ["序号", "材料名称", "规格型号", "单位", "预估年用量",
               "含税报价(元)", "税率%", "产地/品牌", "备注"]
    widths = [6, 22, 20, 8, 12, 14, 8, 16, 14]
    for i, (h, w) in enumerate(zip(headers, widths), start=1):
        c = ws.cell(row=3, column=i, value=h)
        c.font = Font(name="宋体", size=10, bold=True)
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = border
        c.fill = __import__("openpyxl").styles.PatternFill("solid", fgColor="E8EEF7")
        ws.column_dimensions[c.column_letter].width = w

    r = 4
    for idx, x in enumerate(rows, start=1):
        nm, spec = _split_spec(x["材料"])
        vals = [idx, nm, spec, x["单位"], x.get("涉及子目数"), "", "12.75", "", ""]
        for ci, v in enumerate(vals, start=1):
            c = ws.cell(row=r, column=ci, value=v)
            c.font = Font(name="宋体", size=10)
            c.border = border
            c.alignment = Alignment(horizontal="center" if ci not in (2, 3) else "left",
                                    vertical="center", wrap_text=True)
        ws.row_dimensions[r].height = 22
        r += 1

    r += 1
    ws.cell(row=r, column=1, value="报价说明：1) 报价为运至施工现场含税价，含运输、包装、卸车费用；"
                                   "2) 税率按实际填写（一般材料 12.75%、砂石/商品混凝土 3.01%）；"
                                   "3) 报价有效期不少于 30 天；4) 需附营业执照与产品合格证复印件。")
    ws.cell(row=r, column=1).font = Font(name="宋体", size=9)
    ws.cell(row=r, column=1).alignment = Alignment(wrap_text=True, vertical="top")
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=9)
    ws.row_dimensions[r].height = 46

    r += 2
    ws.cell(row=r, column=1, value="报价单位（盖章）：____________________")
    ws.cell(row=r, column=6, value="联系人/电话：____________________")
    ws.cell(row=r, column=1).font = Font(name="宋体", size=10)
    ws.cell(row=r, column=6).font = Font(name="宋体", size=10)

    r += 2
    ws.cell(row=r, column=1, value="日期：______年____月____日")
    ws.cell(row=r, column=1).font = Font(name="宋体", size=10)

    ws.page_setup.orientation = "portrait"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_title_rows = "3:3"

    os.makedirs(os.path.dirname(path), exist_ok=True)
    wb.save(path)
    return path


def main() -> int:
    rows = gather(300)
    p = export(rows)
    print("询价单 %d 行 → %s" % (len(rows), p))
    for x in rows[:6]:
        nm, spec = _split_spec(x["材料"])
        print("   %-16s %-14s %-5s 子目%3d 建议:%s"
              % (nm[:14], spec[:12], x["单位"], x["涉及子目数"], x["建议"][:20]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
