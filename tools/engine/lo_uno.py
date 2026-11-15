# -*- coding: utf-8 -*-
"""LibreOffice 26.2 UNO 客户端库（江西省工程计价自用软件 P0）。

实测分工（2026-11-07，LibreOffice 26.2.1.2 buildid 620）：
  * soffice 必须由 PowerShell/Start-Process 这种「脱离 python」的方式启动，见 10_uno_probe.ps1；
    从 python 里 Popen 起 soffice，启动器立即退出(-1)，连不上。
  * UNO 客户端必须用 LibreOffice 自带 python
    C:\\Program Files\\LibreOffice\\program\\python.exe (3.12.12)；
    用 D:\\工作\\audit\\.venv (3.12.15) 里 import uno 能过，但第一次真正的 UNO 调用就会
    "Binary URP bridge disposed during call"（实测 2026-11-07 11:10）。
  * 所以：本文件用自带 python 跑；校验 XLSX 用 venv + openpyxl 另跑（11_verify_xlsx.py）。
"""
import os
import sys
import pathlib

LO_PROGRAM = r"C:\Program Files\LibreOffice\program"
if LO_PROGRAM not in sys.path:
    sys.path.append(LO_PROGRAM)

import uno  # noqa: E402
from com.sun.star.beans import PropertyValue  # noqa: E402


def pv(name, value):
    p = PropertyValue()
    p.Name = name
    p.Value = value
    return p


def file_url(path):
    return uno.systemPathToFileUrl(os.path.abspath(str(path)))


def connect(port=2070, timeout=60):
    """连上已在运行的 soffice（socket acceptor）。"""
    local = uno.getComponentContext()
    resolver = local.ServiceManager.createInstanceWithContext(
        "com.sun.star.bridge.UnoUrlResolver", local)
    url = "uno:socket,host=127.0.0.1,port=%d;urp;StarOffice.ComponentContext" % port
    import time
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        try:
            return resolver.resolve(url)
        except Exception as e:
            last = e
            time.sleep(0.5)
    raise RuntimeError("UNO connect failed port=%d: %r" % (port, last))


def desktop_of(ctx):
    return ctx.ServiceManager.createInstanceWithContext(
        "com.sun.star.frame.Desktop", ctx)


def fill_and_export(ctx, template, values, out_xlsx, out_pdf, formulas=None):
    """读 .ods 模板 → 替换 {{锚点}} → 写公式 → 导出 XLSX + PDF，返回导出的单元格快照。"""
    doc = desktop_of(ctx).loadComponentFromURL(file_url(template), "_blank", 0,
                                               (pv("Hidden", True),))
    sh = doc.getSheets().getByIndex(0)
    cursor = sh.createCursor()
    cursor.gotoEndOfUsedArea(False)
    end_r = cursor.RangeAddress.EndRow
    end_c = cursor.RangeAddress.EndColumn
    a = sh.getCellRangeByName  # noqa: F841
    for r in range(end_r + 1):
        for c in range(end_c + 1):
            cell = sh.getCellByPosition(c, r)
            text = cell.getString()
            if "{{" not in text:
                continue
            for k, v in values.items():
                text = text.replace("{{%s}}" % k, str(v))
            cell.String = text
    for addr, formula in (formulas or {}).items():
        sh.getCellRangeByName(addr).Formula = formula
    doc.calculateAll()

    for p in (out_xlsx, out_pdf):
        if os.path.exists(p):
            os.remove(p)
    doc.storeToURL(file_url(out_xlsx), (pv("FilterName", "Calc MS Excel 2007 XML"),))
    doc.storeToURL(file_url(out_pdf), (pv("FilterName", "calc_pdf_Export"),))

    # 导出前把关键单元格取值记下来（Calc 自己算的结果）
    snapshot = {}
    for addr in ("E6", "E7", "E8", "E9", "E10", "E11", "E12", "F15", "D2", "C6"):
        try:
            cell = sh.getCellRangeByName(addr)
            v = cell.getValue()
            snapshot[addr] = {"value": v if v != 0 or cell.getType().value == "FORMULA" else 0,
                              "string": cell.getString()}
        except Exception as e:
            snapshot[addr] = {"error": str(e)}
    try:
        doc.close(True)
    except Exception as e:  # LibreOffice 26.2 实测 close 上偶发断桥；导出已完成，记警告不算失败
        print('WARN close failed:', type(e).__name__, e)
    return snapshot


def terminate(ctx):
    try:
        desktop_of(ctx).terminate()
        return True
    except Exception:
        return False


def main():
    """被 ps1 调用：connect → (建模板) → 填数导出 → 写 probe_report.json。"""
    import json
    import time

    port = int(os.environ.get("UNO_PORT", "2070"))
    base = pathlib.Path(os.environ.get("BASE_DIR", r"D:\dsh\计价软件")).resolve()
    outdir = base / "out" / "engine" / "lo"
    outdir.mkdir(parents=True, exist_ok=True)
    tpl = outdir / "单位工程费汇总_模板.ods"
    xlsx = outdir / "单位工程费汇总_填数.xlsx"
    pdf = outdir / "单位工程费汇总_填数.pdf"

    FBFX, CS, AREA = 1234567.89, 98765.43, 1000.0
    RATE_GF, RATE_SJ = 0.279, 0.09
    values = {
        "project_name": "停车场工程（P0 非真实样例）",
        "project_code": "P0-DEMO-001",
        "price_mode": "清单计价·一般计税",
        "base_fbfx": "清单 10 项合价合计",
        "amt_fbfx": FBFX,
        "base_cs": "单价措施 45,678.90 + 总价措施 53,086.53",
        "amt_cs": CS,
        "base_qt": "暂列金额+计日工+总承包服务费",
        "amt_qt": 0,
        "base_gf": "分部分项+措施+其他",
        "rate_gf": "27.90",
        "amt_gf": 0,
        "base_sj": "税前造价",
        "rate_sj": "9.00",
        "amt_sj": 0,
        "amt_zj": 0,
        "area_m2": "%.2f" % AREA,
        "amt_danfang": 0,
        "qty": "12.5",
        "unit_price": "88.40",
    }
    formulas = {
        "E6": "=%r" % FBFX,
        "E7": "=%r" % CS,
        "E8": "=0",
        "E9": "=ROUND((E6+E7+E8)*%r;2)" % RATE_GF,
        "E10": "=ROUND((E6+E7+E8+E9)*%r;2)" % RATE_SJ,
        "E11": "=E6+E7+E8+E9+E10",
        "E12": "=ROUND(E11/%r;2)" % AREA,
        "F15": "=D15*E15",
    }

    t0 = time.time()
    ctx = connect(port)
    connect_s = round(time.time() - t0, 2)
    build_ms = None
    if not tpl.exists():
        raise SystemExit('template ODS missing: %s (run 12_make_template_xlsx.py + soffice --convert-to ods first)' % tpl)
    t2 = time.time()
    snapshot = fill_and_export(ctx, tpl, values, xlsx, pdf, formulas=formulas)
    fill_ms = round((time.time() - t2) * 1000, 1)

    e6, e7, e8 = FBFX, CS, 0.0
    e9 = round((e6 + e7 + e8) * RATE_GF, 2)
    e10 = round((e6 + e7 + e8 + e9) * RATE_SJ, 2)
    e11 = e6 + e7 + e8 + e9 + e10
    report = {
        "env": {"soffice_exe": os.path.join(LO_PROGRAM, "soffice.exe"),
                "soffice_version": "26.2.1.2", "buildid": 620,
                "client_python": sys.executable, "client_python_version": sys.version.split()[0],
                "uno_module": uno.__file__, "port": port},
        "timing": {"connect_s": connect_s, "build_template_ms": build_ms,
                   "fill_and_export_ms": fill_ms},
        "files": {"template_ods": str(tpl), "template_ods_bytes": tpl.stat().st_size,
                  "xlsx": str(xlsx), "xlsx_bytes": xlsx.stat().st_size,
                  "pdf": str(pdf), "pdf_bytes": pdf.stat().st_size},
        "snapshot_from_libreoffice": snapshot,
        "expect": {"E6": e6, "E7": e7, "E8": e8, "E9": e9, "E10": e10,
                   "E11": round(e11, 2), "E12": round(e11 / AREA, 2),
                   "F15": round(12.5 * 88.40, 2)},
        "note": "本文件由 UNO 客户端写出；XLSX 数值由 11_verify_xlsx.py 用 openpyxl 独立回读核对",
    }
    (outdir / "probe_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    terminate(ctx)
    print("UNO_FILL_DONE", json.dumps({k: report["files"][k + "_bytes"]
                                       for k in ("template_ods", "xlsx", "pdf")},
                                      ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
