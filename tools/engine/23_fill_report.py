# -*- coding: utf-8 -*-
"""P1-2 报表填充（LibreOffice 自带 python + UNO）。

输入：out\\engine\\samples_result.json（20_calc.py 引擎输出）
      out\\engine\\report\\单位工程费用汇总_模板.ods（22_make_report_template.py 生成 xlsx 后转 ODS）
输出：每个样例一份 XLSX + PDF，并写 report_result.json（含 Calc 自算校验值）

必须用 LibreOffice 自带 python（venv 的 uno 首次调用即断桥）：
  $env:PYTHONUTF8='1'; $env:UNO_PORT='2080'
  & 'C:\\Program Files\\LibreOffice\\program\\python.exe' tools\\engine\\23_fill_report.py
soffice 服务端由 20_engine_report.ps1 起。
"""
import io
import json
import os
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
BASE = HERE.parent.parent
sys.path.insert(0, str(HERE))
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

import lo_uno  # noqa: E402
from com.sun.star.beans import PropertyValue  # noqa: E402

OUTDIR = BASE / "out" / "engine" / "report"
RESULT = BASE / "out" / "engine" / "samples_result.json"
MAX_ROWS = 45
TAIL = 6 + MAX_ROWS + 1          # 与 22_make_report_template.py 一致


def pv(n, v):
    p = PropertyValue()
    p.Name = n
    p.Value = v
    return p


def fill_one(ctx, tpl, sample, out_stem):
    """把一个样例的逐步留痕填进模板，返回 (xlsx, pdf, checks, rows_used)。"""
    steps = sample["data"]["步骤"]
    n = len(steps)
    if n > MAX_ROWS:
        raise RuntimeError("步骤 %d 行超过模板 %d 行，先改模板 MAX_ROWS" % (n, MAX_ROWS))

    doc = lo_uno.desktop_of(ctx).loadComponentFromURL(
        lo_uno.file_url(tpl), "_blank", 0, (pv("Hidden", True),))
    sh = doc.getSheets().getByIndex(0)

    # 1) 文本锚点：顶部信息 + 每行 no/name/basis/formula
    top = {
        "project_name": sample.get("name", ""),
        "mode": sample["data"].get("模式", ""),
        "tax_mode": sample["data"].get("计税", ""),
        "rate_set": sample["data"].get("费率集", ""),
    }
    for i, st in enumerate(steps):
        top["r%d_no" % i] = st["no"]
        top["r%d_name" % i] = st["name"]
        top["r%d_basis" % i] = st["basis_desc"] or ""
        top["r%d_formula" % i] = st["formula"] or ""
    cursor = sh.createCursor()
    cursor.gotoEndOfUsedArea(False)
    end_r = cursor.RangeAddress.EndRow
    end_c = cursor.RangeAddress.EndColumn
    for r in range(end_r + 1):
        for c in range(end_c + 1):
            cell = sh.getCellByPosition(c, r)
            text = cell.getString()
            if "{{" not in text:
                continue
            for k, v in top.items():
                text = text.replace("{{%s}}" % k, str(v))
            cell.String = text

    # 2) 数值列：基数 D、费率 E、金额 F（设为数值，不写字符串，便于 Calc 复算与 XLSX 回读）
    for i, st in enumerate(steps):
        r = 6 + i
        for col, key, is_pct in ((3, "base", False), (4, "rate", True), (5, "amount", False)):
            cell = sh.getCellByPosition(col, r - 1)
            v = st.get(key)
            if v is None:
                cell.String = ""
            else:
                cell.setValue(float(v))
    # 3) 模板多余行清空（避免残留锚点或旧值）
    for i in range(n, MAX_ROWS):
        r = 6 + i
        for col in range(7):
            cell = sh.getCellByPosition(col, r - 1)
            if "{{" in cell.getString():
                cell.String = ""
            elif col in (3, 4, 5):
                cell.setValue(0)

    # 4) 找「税金」「总造价」行，写 Calc 复算校验公式（公式用 ; 作参数分隔符，zh-CN 实测）
    def find(*names):
        for i, st in enumerate(steps):
            if st["name"] in names or st["no"] in names:
                return 6 + i
        return None

    tax_row = find("税金")
    total_row = find("工程总造价")
    checks = {}

    def set_check(row_idx, formula):
        c = sh.getCellRangeByName("F%d" % row_idx)
        c.Formula = formula

    if tax_row:
        checks["tax_formula_cell"] = "F%d" % (TAIL + 1)
        set_check(TAIL + 1, "=ROUND(D%d*E%d%%-F%d;2)" % (tax_row, tax_row, tax_row))
    if tax_row and total_row:
        checks["total_formula_cell"] = "F%d" % (TAIL + 2)
        set_check(TAIL + 2, "=ROUND(D%d+F%d-F%d;2)" % (tax_row, tax_row, total_row))

    doc.calculateAll()

    values = {}
    for label, addr in checks.items():
        if label.endswith("cell"):
            values[label] = sh.getCellRangeByName(addr).getValue()

    xlsx = OUTDIR / (out_stem + ".xlsx")
    pdf = OUTDIR / (out_stem + ".pdf")
    for p in (xlsx, pdf):
        if p.exists():
            p.unlink()
    doc.storeToURL(lo_uno.file_url(xlsx), (pv("FilterName", "Calc MS Excel 2007 XML"),))
    doc.storeToURL(lo_uno.file_url(pdf), (pv("FilterName", "calc_pdf_Export"),))
    try:
        doc.close(True)
    except Exception as e:  # 26.2 实测 close 偶发断桥，产物已写出
        print("WARN close failed:", type(e).__name__, e)
    return runtime_result(sample, steps, xlsx, pdf, checks, values)


def runtime_result(sample, steps, xlsx, pdf, checks, values):
    rows = {}
    for i, st in enumerate(steps):
        rows[str(6 + i)] = {"no": st["no"], "name": st["name"],
                            "amount": st["amount"], "base": st["base"]}
    return {
        "sample": sample.get("name", ""),
        "mode": sample["data"].get("模式", ""),
        "step_count": len(steps),
        "xlsx": str(xlsx), "xlsx_bytes": xlsx.stat().st_size if xlsx.exists() else 0,
        "pdf": str(pdf), "pdf_bytes": pdf.stat().st_size if pdf.exists() else 0,
        "calc_checks": checks,
        "calc_check_values": values,
        "rows": rows,
        "engine_total": sample["data"]["明细"].get("工程总造价"),
    }


def main():
    OUTDIR.mkdir(parents=True, exist_ok=True)
    tpl = OUTDIR / "单位工程费用汇总_模板.ods"
    if not tpl.exists():
        raise SystemExit("模板 ODS 不存在：%s（先跑 22_make_report_template.py + soffice --convert-to ods）" % tpl)
    result = json.loads(RESULT.read_text(encoding="utf-8"))
    port = int(os.environ.get("UNO_PORT", "2080"))
    ctx = lo_uno.connect(port)

    # 两个样例各出一份 PDF（样例3 是审核对账表，走 03 文档的输出，不在这里出文书）
    plan = [("定额计价_单位工程费用汇总", result["samples"][0]),
            ("清单计价_单位工程费用汇总", result["samples"][1])]
    reports = []
    for stem, sample in plan:
        rep = fill_one(ctx, tpl, sample, stem)
        reports.append(rep)
        print("REPORT", stem, "steps", rep["step_count"], "xlsx", rep["xlsx_bytes"],
              "pdf", rep["pdf_bytes"], "checks", rep["calc_check_values"], flush=True)

    out = {"template_ods": str(tpl), "source": str(RESULT), "reports": reports}
    (OUTDIR / "report_result.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("REPORT_DONE", json.dumps([(r["xlsx_bytes"], r["pdf_bytes"]) for r in reports]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
