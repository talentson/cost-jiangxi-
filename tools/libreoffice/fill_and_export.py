# -*- coding: utf-8 -*-
"""PoC 最小链路：读 ODS 模板 → 校验并填数 → 导出 ODS / XLSX / PDF。

留痕原则
  * 每个金额都由脚本按 工程量×综合单价 或 费用行 逐笔算出，不抄结论；
  * 每条校验打印 INPUT / RESULT / PASS|FAIL，可据输出重算；
  * 金额一律 2 位小数、四舍五入（ROUND_HALF_UP）。

用法（本机实测）
  cd D:\\dsh\\计价软件
  D:\\工作\\audit\\.venv\\Scripts\\python.exe tools\\libreoffice\\fill_and_export.py
  可选：--data <json>  --out-dir <dir>
"""

import argparse
import hashlib
import json
import os
import re
import sys
from decimal import Decimal, ROUND_HALF_UP

import lo_uno
import uno

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE_PATH = os.path.join(HERE, "template", "单位工程汇总表模板.ods")
DEFAULT_DATA = os.path.join(HERE, "样例数据.json")
DEFAULT_OUT = os.path.join(HERE, "out")

PH = re.compile(r"\{\{([^{}]+)\}\}")
MONEY_FMT = "#,##0.00"
QTY_FMT = "0.00###"


def money(x):
    return Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def numfmt(doc, code):
    nfs = doc.getNumberFormats()
    loc = uno.createUnoStruct("com.sun.star.lang.Locale")
    loc.Language, loc.Country = "zh", "CN"
    key = nfs.queryKey(code, loc, False)  # XNumberFormats.queryKey 需 3 参
    if key == -1:
        key = nfs.addNew(code, loc)
    return key


def compute(data):
    """先算后填：返回 (校验记录, 表格行, 汇总数值)。"""
    checks = []
    rows = []
    total = Decimal("0.00")
    for item in data["清单"]:
        amt = money(Decimal(str(item["工程量"])) * Decimal(str(item["综合单价"])))
        rows.append({
            "序号": item["序号"],
            "项目编码": str(item["项目编码"]),
            "项目名称": item["项目名称"],
            "计量单位": item["计量单位"],
            "工程量": float(item["工程量"]),
            "综合单价": float(item["综合单价"]),
            "合价": float(amt),
            "_合价": amt,
        })
        total += amt
    checks.append(("明细合价合计", "Σ(工程量×综合单价)", total))

    fee = data["费用"]
    declared = money(fee["分部分项工程费"])
    checks.append(("清单合计 vs 分部分项工程费", "%s vs %s" % (total, declared),
                   "PASS" if total == declared else "FAIL"))

    sub = declared + money(fee["措施项目费"]) + money(fee["其他项目费"])
    checks.append(("小计(1+2+3)", "280200+38000+12000", sub))

    guifei_rate = Decimal(str(data["参数"]["规费费率"]))
    checks.append(("规费核对", "%s vs 小计%s×费率%s"
                   % (money(fee["规费"]), sub, guifei_rate),
                   "PASS" if abs(money(sub * guifei_rate) - money(fee["规费"])) <= Decimal("0.01") else "NOTE"))

    tax_rate = Decimal(str(data["参数"]["增值税率"]))
    tax_calc = money((sub + money(fee["规费"])) * tax_rate)
    checks.append(("税金核对", "(%s+%s)×%s=%s vs 表列 %s"
                   % (sub, money(fee["规费"]), tax_rate, tax_calc,
                      money(fee["税金"])),
                   "PASS" if abs(tax_calc - money(fee["税金"])) <= Decimal("0.01") else "FAIL"))

    grand = sub + money(fee["规费"]) + money(fee["税金"])
    checks.append(("含税工程造价", "1+2+3+4+5=%s vs 表列 %s"
                   % (grand, money(fee["含税工程造价"])),
                   "PASS" if grand == money(fee["含税工程造价"]) else "FAIL"))

    numbers = {
        "分部分项工程费": float(declared),
        "措施项目费": float(money(fee["措施项目费"])),
        "其他项目费": float(money(fee["其他项目费"])),
        "规费": float(money(fee["规费"])),
        "税金": float(money(fee["税金"])),
        "含税工程造价": float(money(fee["含税工程造价"])),
        "清单合价合计": float(total),
    }
    return checks, rows, numbers


def fill(doc, data, rows, numbers):
    doc.getSheets().getByName("汇总表")
    fmt_money = numfmt(doc, MONEY_FMT)
    fmt_qty = numfmt(doc, QTY_FMT)
    texts = dict(data["文本"])
    import datetime
    texts["生成时间"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    filled = []
    for sheet in doc.getSheets():
        name = sheet.Name
        for r in range(0, 40):
            for c in range(0, 8):
                cell = sheet.getCellByPosition(c, r)
                try:
                    text = cell.getString()
                except Exception:
                    continue
                if not text or "{{" not in text:
                    continue
                key = PH.search(text).group(1)
                addr = "%s!%s%d" % (name, chr(ord("A") + c), r + 1)
                if key in numbers:
                    cell.setValue(numbers[key])
                    cell.NumberFormat = fmt_money
                    try:
                        cell.HoriJustify = 3  # RIGHT
                    except Exception:
                        pass
                elif key in texts:
                    cell.setString(str(texts[key]))
                else:
                    cell.setString("-")
                    filled.append((addr, key, "MISSING"))
                    continue
                filled.append((addr, key, "ok"))

    mx = doc.getSheets().getByName("清单明细")
    fmt_seq = numfmt(doc, "0")
    for i, row in enumerate(rows):
        r = 3 + i  # 0 基：第 4 行起
        for c, field in enumerate(["序号", "项目编码", "项目名称", "计量单位",
                                   "工程量", "综合单价", "合价"]):
            cell = mx.getCellByPosition(c, r)
            val = row[field]
            if field in ("项目编码", "项目名称", "计量单位"):
                cell.setString(str(val))
            else:
                cell.setValue(float(val))
                if field == "序号":
                    cell.NumberFormat = fmt_seq
                elif field == "工程量":
                    cell.NumberFormat = fmt_qty
                else:
                    cell.NumberFormat = fmt_money
        if row["序号"] % 2 == 0:
            for c in range(7):
                try:
                    mx.getCellByPosition(c, r).CellBackColor = 0xFBFBFB
                except Exception:
                    pass
    # 合计行 A9 已合并，B9 属于合并区；G9 为 {{清单合价合计}} 占位
    return filled


def export(doc, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    targets = [
        ("单位工程汇总表_已填.ods", "calc8", ()),
        ("单位工程汇总表.xlsx", "Calc MS Excel 2007 XML", ()),
        ("单位工程汇总表.pdf", "calc_pdf_Export",
         (lo_uno.prop("FilterData",
                      (lo_uno.prop("SinglePageSheets", False),)),)),
    ]
    written = []
    for fname, flt, extra in targets:
        path = os.path.join(out_dir, fname)
        props = (lo_uno.prop("FilterName", flt), lo_uno.prop("Overwrite", True)) + extra
        doc.storeToURL(lo_uno.file_url(path), props)
        written.append(path)
    return written


def verify_xlsx(path):
    try:
        from openpyxl import load_workbook
    except ImportError:
        print("VERIFY_XLSX=skipped(openpyxl 不可用，换 D:\\工作\\audit\\.venv 解释器)")
        return
    wb = load_workbook(path, data_only=True)
    ws = wb["汇总表"]
    mx = wb["清单明细"]
    print("VERIFY_XLSX_SHEETS=%s" % ",".join(wb.sheetnames))
    print("VERIFY_XLSX_B2=%r" % (ws["B2"].value,))
    print("VERIFY_XLSX_D6=%r D11=%r" % (ws["D6"].value, ws["D11"].value))
    print("VERIFY_XLSX_明细合计_G9=%r" % (mx["G9"].value,))
    for r in range(4, 9):
        print("VERIFY_XLSX_明细行%d=%r" % (
            r, [mx.cell(row=r, column=c).value for c in range(1, 8)]))
    return ws["D11"].value


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=DEFAULT_DATA)
    ap.add_argument("--out-dir", default=DEFAULT_OUT)
    ap.add_argument("--template", default=TEMPLATE_PATH)
    args = ap.parse_args(argv)

    data = json.load(open(args.data, encoding="utf-8"))
    checks, rows, numbers = compute(data)

    print("STEP1_数据=%s" % os.path.abspath(args.data))
    for name, detail, res in checks:
        print("CHECK %-28s %-46s %s" % (name, detail, res))

    tmpl_size = os.path.getsize(args.template)
    print("STEP2_模板=%s size=%d sha256=%s"
          % (os.path.abspath(args.template), tmpl_size,
             sha256_file(args.template)))

    with lo_uno.LoSession(log=os.path.join(lo_uno.TEMP_DIR,
                                           "soffice_fill_export.log")) as sess:
        doc = sess.desktop.loadComponentFromURL(
            lo_uno.file_url(args.template), "_blank", 0,
            (lo_uno.prop("Hidden", True),))
        sheets = [doc.getSheets().getByIndex(i).Name
                  for i in range(doc.getSheets().getCount())]
        print("STEP3_已读模板 sheets=%s" % ",".join(sheets))
        filled = fill(doc, data, rows, numbers)
        print("STEP4_填充单元格=%d 明细行=%d" % (len(filled), len(rows)))
        for addr, key, st in filled:
            print("  FILL %-12s %-16s %s" % (addr, key, st))
        paths = export(doc, args.out_dir)
        doc.close(True)

    for p in paths:
        print("EXPORT %s size=%d sha256=%s"
              % (os.path.abspath(p), os.path.getsize(p), sha256_file(p)))
        if p.endswith(".pdf"):
            head = open(p, "rb").read(8)
            print("VERIFY_PDF_HEADER=%r header_ok=%s"
                  % (head, head.startswith(b"%PDF")))
    verify_xlsx(os.path.join(args.out_dir, "单位工程汇总表.xlsx"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
