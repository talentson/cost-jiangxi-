# -*- coding: utf-8 -*-
"""A 轨导入器：广联达 GCCP 导出的 Excel（清单/汇总/人材机）-> 引擎可对账的标准化 CSV + 差异报告。

用法：
  & 'D:\\工作\\audit\\.venv\\Scripts\\python.exe' tools\\engine\\36_import_gccp_export.py [xlsx路径]
  不给路径则扫 samples\\导出\\*.xlsx 与 samples\\GBQ样本\\*.xlsx，没有就报「待用户导出」退出 0。

做法：不假设固定表头，按关键词命中列（编码/名称/单位/工程量/综合单价/合价/金额/费率/计算基础），
每个 sheet 判成 清单表 / 汇总表 / 人材机表 / 未知；清单表做三条硬校验：
  ① 合价 = 工程量 × 综合单价（容差 0.01）  ② 合计行 = Σ合价  ③ 编码合法（12 位或 01B001 型）
输出：out\\a_track\\<xlsx名>\\*.csv + 对账报告.json（含逐行差异与归类）

复现（用合成样例自测）：
  & 'D:\\工作\\audit\\.venv\\Scripts\\python.exe' tools\\engine\\36_import_gccp_export.py "D:\\审计业务\\_分析工作\\2026-停车场竣工图\\_cad_out\\审核_20261106\\_selftest\\广联达导出_合成样例_非真实工程数据.xlsx"
"""
import csv
import io
import json
import pathlib
import re
import sys

import openpyxl

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
BASE = pathlib.Path(__file__).resolve().parent.parent.parent
OUT = BASE / "out" / "a_track"

COLS = {
    "seq": ["序号"],
    "code": ["项目编码", "清单编码", "编码", "定额编号"],
    "name": ["项目名称", "清单名称", "名称"],
    "feature": ["项目特征", "特征描述", "项目特征描述"],
    "unit": ["计量单位", "单位"],
    "qty": ["工程量", "数量"],
    "price": ["综合单价", "单价"],
    "amount": ["合价", "金额"],
    "base": ["计算基础", "计费基数"],
    "rate": ["费率"],
}
CODE_OK = re.compile(r"^(\d{12}|\d{2}B\d{3})$")


def norm(v):
    if v is None:
        return ""
    return str(v).replace("\n", " ").strip()


def detect_header(ws, max_scan=12):
    """返回 (header_row_index(1-based), {字段: 列号(1-based)})。"""
    best = (None, {})
    for r in range(1, min(ws.max_row, max_scan) + 1):
        got = {}
        for c in range(1, min(ws.max_column, 30) + 1):
            h = norm(ws.cell(row=r, column=c).value)
            for key, kws in COLS.items():
                if key in got:
                    continue
                if any(k in h for k in kws):
                    got[key] = c
        if len(got) >= 3 and len(got) > len(best[1]):
            best = (r, dict(got))
    return best


def classify(cols):
    if "code" in cols and "qty" in cols and "amount" in cols:
        return "清单表"
    if "name" in cols and "amount" in cols and "qty" not in cols:
        return "汇总表"
    if "name" in cols and "qty" in cols and "price" in cols and "amount" in cols:
        return "人材机表"
    return "未知"


def rows_of(ws, header_row, cols):
    out = []
    for r in range(header_row + 1, ws.max_row + 1):
        rec = {k: ws.cell(row=r, column=c).value for k, c in cols.items()}
        if all(norm(v) == "" for v in rec.values()):
            continue
        rec["_row"] = r
        out.append(rec)
    return out


def num(v):
    try:
        return float(str(v).replace(",", "").strip())
    except Exception:
        return None


def audit_list(rows):
    checks, sum_amt, sum_recalc = [], 0.0, 0.0
    total_declared = None
    for rec in rows:
        seq = norm(rec.get("seq"))
        code = norm(rec.get("code"))
        name = norm(rec.get("name"))
        if seq == "合计" or (not code and seq == ""):
            if seq == "合计":
                total_declared = num(rec.get("amount"))
            continue
        qty, price, amount = num(rec.get("qty")), num(rec.get("price")), num(rec.get("amount"))
        if qty is None or price is None or amount is None:
            checks.append({"行": rec["_row"], "编码": code, "名称": name, "判定": "待核实：单元格非数值"})
            continue
        recalc = round(qty * price + 1e-12, 2)
        diff = round(amount - recalc, 2)
        sum_amt = round(sum_amt + amount, 2)
        sum_recalc = round(sum_recalc + recalc, 2)
        flags = []
        if abs(diff) > 0.01:
            flags.append("合价不符 %+.2f" % diff)
        if not CODE_OK.match(code):
            flags.append("编码非法")
        if price == 0:
            flags.append("单价为0")
        if qty < 0:
            flags.append("负工程量")
        checks.append({"行": rec["_row"], "序号": seq, "编码": code, "名称": name,
                       "工程量": qty, "综合单价": price, "导出合价": amount,
                       "复算合价": recalc, "合价差": diff, "判定": "；".join(flags) or "通过"})
    return {"逐行": checks, "导出合计": total_declared, "合价列求和": sum_amt,
            "按量价复算合计": sum_recalc,
            "合计差(导出-合价列)": (round(total_declared - sum_amt, 2)
                               if total_declared is not None else None),
            "复算差(合价列-量价)": round(sum_amt - sum_recalc, 2)}


def main(argv):
    if len(argv) > 1:
        files = [pathlib.Path(argv[1])]
    else:
        files = sorted((BASE / "samples" / "导出").glob("*.xlsx")) + \
                sorted((BASE / "samples" / "GBQ样本").glob("*.xlsx"))
    if not files:
        print("A轨待用户导出：samples\\导出\\ 与 samples\\GBQ样本\\ 下暂无 .xlsx。")
        print("需要：用 GCCP 打开真实工程 -> 导出「单位工程费汇总/分部分项和单价措施清单与计价表/"
              "综合单价分析/人材机汇总」为 xlsx，放进 samples\\导出\\。")
        return 0

    reports = []
    for f in files:
        if not f.exists():
            print("!! 文件不存在:", f)
            continue
        tag = f.stem
        dest = OUT / tag
        dest.mkdir(parents=True, exist_ok=True)
        wb = openpyxl.load_workbook(str(f), data_only=True)
        file_rep = {"文件": str(f), "sheets": {}}
        for ws in wb.worksheets:
            header_row, cols = detect_header(ws)
            kind = classify(cols) if header_row else "未识别表头"
            rep = {"类型": kind, "表头行": header_row, "列映射": cols}
            if header_row:
                rows = rows_of(ws, header_row, cols)
                with open(dest / (ws.title.replace("/", "_") + ".csv"), "w",
                          encoding="utf-8-sig", newline="") as fp:
                    keys = ["_row"] + [k for k in cols]
                    w = csv.DictWriter(fp, fieldnames=keys, extrasaction="ignore")
                    w.writeheader()
                    w.writerows(rows)
                if kind == "清单表":
                    rep["对账"] = audit_list(rows)
                rep["行数"] = len(rows)
            file_rep["sheets"][ws.title] = rep
        (dest / "对账报告.json").write_text(
            json.dumps(file_rep, ensure_ascii=False, indent=2), encoding="utf-8")
        reports.append(file_rep)
        print("=" * 80)
        print(f.name)
        for sheet, rep in file_rep["sheets"].items():
            line = "  %-28s -> %-8s 表头行=%s 列=%s" % (sheet, rep["类型"], rep.get("表头行"),
                                                    "/".join(k for k in rep.get("列映射", {})))
            print(line)
            if rep["类型"] == "清单表":
                a = rep["对账"]
                print("     条数 %d  导出合计 %s  合价列 %s  量价复算 %s  合计差 %s" % (
                    len(a["逐行"]), a["导出合计"], a["合价列求和"], a["按量价复算合计"],
                    a["合计差(导出-合价列)"]))
                for c in a["逐行"]:
                    if c["判定"] != "通过":
                        print("     R%-3s %-16s %s" % (c["行"], c.get("编码", ""), c["判定"]))
        print("  报告:", dest / "对账报告.json")
    (OUT / "_summary.json").write_text(json.dumps(reports, ensure_ascii=False, indent=2),
                                       encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
