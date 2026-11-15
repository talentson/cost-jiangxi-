# -*- coding: utf-8 -*-
"""用 openpyxl 独立回读 UNO 导出的 XLSX，核对金额链，产出最终 PASS/FAIL。

必须用 venv python 跑（自带 python 没有 openpyxl）：
  & 'D:\\工作\\audit\\.venv\\Scripts\\python.exe' tools\\engine\\11_verify_xlsx.py
"""
import json
import os
import sys
import pathlib

import openpyxl

BASE = pathlib.Path(__file__).resolve().parent.parent.parent
OUTDIR = BASE / "out" / "engine" / "lo"


def main():
    report_path = OUTDIR / "probe_report.json"
    xlsx = OUTDIR / "单位工程费汇总_填数.xlsx"
    pdf = OUTDIR / "单位工程费汇总_填数.pdf"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    expect = report["expect"]
    tpl_values = {"project_name": "停车场工程（P0 非真实样例）"}

    wb = openpyxl.load_workbook(str(xlsx), data_only=True)
    ws = wb["费用汇总"]
    readback = {}
    for addr in ("D2", "C6", "E6", "E7", "E8", "E9", "E10", "E11", "E12", "D15", "E15", "F15"):
        readback[addr] = ws[addr].value

    def close(a, b, tol=0.006):
        try:
            return a is not None and abs(float(a) - float(b)) <= tol
        except Exception:
            return False

    with open(str(pdf), "rb") as f:
        raw = f.read()
    checks = {
        "xlsx_exists": xlsx.exists() and xlsx.stat().st_size > 3000,
        "pdf_exists": pdf.exists() and pdf.stat().st_size > 1000,
        "pdf_has_page": (raw.count(b"/Type /Page") or raw.count(b"/Type/Page")) >= 1,
        "anchor_D2_replaced": readback["D2"] == tpl_values["project_name"],
        "anchor_C6_replaced": readback["C6"] == "清单 10 项合价合计",
        "E6_分部分项": close(readback["E6"], expect["E6"]),
        "E7_措施": close(readback["E7"], expect["E7"]),
        "E8_其他": close(readback["E8"], expect["E8"]),
        "E9_规费": close(readback["E9"], expect["E9"]),
        "E10_税金": close(readback["E10"], expect["E10"]),
        "E11_工程造价": close(readback["E11"], expect["E11"]),
        "E12_单方造价": close(readback["E12"], expect["E12"]),
        "F15_量价复算": close(readback["F15"], expect["F15"]),
    }
    report["verify_openpyxl"] = {
        "xlsx": str(xlsx), "pdf": str(pdf), "readback": readback,
        "checks": checks, "verdict": "PASS" if all(checks.values()) else "FAIL",
        "libreoffice_snapshot": report.get("snapshot_from_libreoffice"),
    }
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report["verify_openpyxl"], ensure_ascii=False, indent=2, default=str))
    print("VERDICT", report["verify_openpyxl"]["verdict"])
    return 0 if report["verify_openpyxl"]["verdict"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
