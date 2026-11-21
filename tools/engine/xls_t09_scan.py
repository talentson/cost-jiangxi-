# -*- coding: utf-8 -*-
"""判定 Excel 导出件是否含「表-09 综合单价分析」工作表（只读，快）。

- .xlsx/.xlsm：直接读 zip 内 xl/workbook.xml，不加载工作簿
- .xls（BIFF）：工作表名以 UTF-16LE 存在 BOUNDSHEET 记录里，做字节搜索
用法：python xls_t09_scan.py [in.csv] [out.csv] [--limit N]
"""
import csv, os, re, sys, time, zipfile
sys.stdout.reconfigure(encoding="utf-8")

IN = r"D:\dsh\计价软件\_tmp\nas_xls.csv"
OUT = r"D:\dsh\计价软件\_tmp\nas_xls_t09.csv"
LIMIT = 0
args = [a for a in sys.argv[1:] if not a.startswith("--")]
for i, a in enumerate(sys.argv):
    if a == "--limit" and i + 1 < len(sys.argv):
        LIMIT = int(sys.argv[i + 1])
if args:
    IN = args[0]
if len(args) > 1:
    OUT = args[1]

SHEET_RE = re.compile(rb'<sheet[^>]*name="([^"]*)"')
PAT_UTF16 = ["表-09".encode("utf-16le"), "综合单价分析".encode("utf-16le")]
PAT_GBK = ["表-09".encode("gbk"), "综合单价分析".encode("gbk")]


def classify(names):
    """返回 (是否含表09, 工作表类型说明)"""
    hits = [n for n in names if "表-09" in n or "综合单价分析" in n]
    if not hits:
        return "否", ""
    kinds = []
    for n in hits:
        if "招投标专用" in n:
            kinds.append("招投标专用")
        elif "不含风险" in n:
            kinds.append("不含风险")
        elif "表-09-1" in n:
            kinds.append("表-09-1技术措施")
        else:
            kinds.append("主表")
    order = ["主表", "不含风险", "招投标专用", "表-09-1技术措施"]
    uniq = [k for k in order if k in kinds]
    return "是", "/".join(uniq)


rows = list(csv.DictReader(open(IN, encoding="utf-8-sig")))
if LIMIT:
    rows = rows[:LIMIT]
out, t0 = [], time.time()
for i, r in enumerate(rows, 1):
    p, ext = r["path"], r["ext"].lower()
    names, err = [], ""
    try:
        if ext in (".xlsx", ".xlsm"):
            with zipfile.ZipFile(p) as z:
                xml = z.read("xl/workbook.xml").decode("utf-8", "replace")
            names = [m.decode("utf-8", "replace") for m in SHEET_RE.findall(xml.encode("utf-8"))]
        else:
            data = open(p, "rb").read()
            has = any(x in data for x in PAT_UTF16) or any(x in data for x in PAT_GBK)
            out.append([p, ext, r["size"], "是" if has else "否",
                        "字节命中" if has else "", ""])
            if i % 100 == 0:
                print("  %d/%d（%.0fs）" % (i, len(rows), time.time() - t0), flush=True)
            continue
    except Exception as e:  # noqa: BLE001
        err = e.__class__.__name__
    flag, kind = classify(names)
    out.append([p, ext, r["size"], flag, kind, ("ERR:%s" % err) if err else ""])
    if i % 100 == 0:
        print("  %d/%d（%.0fs）" % (i, len(rows), time.time() - t0), flush=True)

with open(OUT, "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["path", "ext", "size", "含表09", "表09类型", "备注"])
    w.writerows(out)
n = sum(1 for x in out if x[3] == "是")
print("含表-09 %d / %d -> %s（%.0fs）" % (n, len(out), OUT, time.time() - t0))
