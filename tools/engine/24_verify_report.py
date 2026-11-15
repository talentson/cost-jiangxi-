# -*- coding: utf-8 -*-
"""P1-3 报表回读校验（venv + openpyxl）：核对 UNO 生成的 XLSX 数字与引擎 JSON 是否一致。

必须用 venv 跑：
  & 'D:\\工作\\audit\\.venv\\Scripts\\python.exe' tools\\engine\\24_verify_report.py
"""
import io
import json
import pathlib
import sys

import openpyxl

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
BASE = pathlib.Path(__file__).resolve().parent.parent.parent
OUTDIR = BASE / "out" / "engine" / "report"
MAX_ROWS = 45
TAIL = 6 + MAX_ROWS + 1


def main():
    rr = json.loads((OUTDIR / "report_result.json").read_text(encoding="utf-8"))
    all_ok = True
    report = []
    for rep in rr["reports"]:
        xlsx = pathlib.Path(rep["xlsx"])
        pdf = pathlib.Path(rep["pdf"])
        wb = openpyxl.load_workbook(str(xlsx), data_only=True)
        ws = wb["费用汇总"]
        checks = {}
        checks["xlsx_exists"] = xlsx.exists() and xlsx.stat().st_size > 5000
        checks["pdf_exists"] = pdf.exists() and pdf.stat().st_size > 5000
        if checks["pdf_exists"]:
            raw = pdf.read_bytes()
            checks["pdf_page_marker"] = (raw.count(b"/Type /Page") or raw.count(b"/Type/Page")) >= 1
        checks["title"] = ws["A1"].value is not None and "费用汇总" in str(ws["A1"].value)
        checks["project_name"] = ws["B2"].value == rep["sample"]
        checks["mode"] = ws["E2"].value == rep["mode"]
        # 行数 = 引擎步骤数
        n_rows = 0
        for i in range(MAX_ROWS):
            v = ws.cell(row=6 + i, column=1).value
            if v not in (None, ""):
                n_rows += 1
        checks["row_count"] = n_rows == rep["step_count"]
        # 逐行金额与引擎 JSON 一致（容差 0.005）
        bad = []
        for addr, row in rep["rows"].items():
            v = ws.cell(row=int(addr), column=6).value
            want = row["amount"]
            if want is None:
                continue
            if v is None or abs(float(v) - float(want)) > 0.005:
                bad.append((addr, row["name"], want, v))
        checks["all_amounts_match"] = not bad
        # Calc 自算校验：两项差额应≈0
        v1 = ws.cell(row=TAIL + 1, column=6).value
        v2 = ws.cell(row=TAIL + 2, column=6).value
        checks["calc_tax_check"] = v1 is not None and abs(float(v1)) < 0.005
        checks["calc_total_check"] = v2 is not None and abs(float(v2)) < 0.005
        # 总造价行 = 引擎总造价
        total_row = None
        for i, (addr, row) in enumerate(rep["rows"].items()):
            if row["no"] in ("十", "七"):
                total_row = (int(addr), row)
        checks["total_amount"] = (total_row is not None and
                                  abs(float(ws.cell(row=total_row[0], column=6).value)
                                      - float(rep["engine_total"])) < 0.005)
        ok = all(checks.values())
        all_ok = all_ok and ok
        report.append({"sample": rep["sample"], "xlsx": str(xlsx), "pdf": str(pdf),
                       "step_count": rep["step_count"], "checks": checks,
                       "calc_check_values": {"tax": v1, "total": v2},
                       "mismatched_amounts": bad[:10],
                       "verdict": "PASS" if ok else "FAIL"})
    rr["verify"] = {"reports": report,
                    "verdict": "PASS" if all_ok else "FAIL"}
    (OUTDIR / "report_result.json").write_text(
        json.dumps(rr, ensure_ascii=False, indent=2), encoding="utf-8")
    for r in report:
        print(r["sample"], "->", r["verdict"], json.dumps(r["checks"], ensure_ascii=False),
              "calc", r["calc_check_values"], "mismatch", len(r["mismatched_amounts"]))
    print("VERDICT", rr["verify"]["verdict"])
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
