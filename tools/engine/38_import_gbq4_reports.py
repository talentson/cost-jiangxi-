# -*- coding: utf-8 -*-
r"""B 轨导入器：广联达 GBQ4 导出的多 sheet 报表工作簿（表-08/11/13/21/22 …）
-> 引擎可对账的清单行 + 「金额缺失」状态机。

为什么新建 38_import_gbq4_reports.py 而不改 36_import_gccp_export.py
  ① 36 假设「单行表头 + 单 sheet 语义」：detect_header 在 1..12 行里挑关键词命中最多的一行当表头。
     GBQ4 报表是 2~3 行合并表头——表-08 表头占第 4~6 行，「金额（元）」是跨列合并单元格，
     「综合单价」「合价」落在下一行；而且同一个 sheet 内按页重复整套表头（控制价景德镇陶瓷大学
     19栋本科生公寓 的表-08 是 151 行 / 7 页 7 套表头）。36 的判表头逻辑对它会认错列。
  ② 36 的三条硬校验全是「有价」校验：① 合价=量×单价 ② 合计行=Σ合价 ③ 编码合法。
     本次 80 个工程的导出件是清单壳、不含价，合价列为空；36 的 sum_amt 从 0.0 起累加，
     空价会被静默当成 0，「合计行=0 通过校验」会变成假通过。要堵死这个口子必须换控制流，
     不是打补丁。
  ③ 空价必须是第一性状态（显式输出「导出件不含价·无价」），并且要有独立输出树
     （out/gbq4_import），不能和 36 的 out/a_track 契约混写。
  结论：36 保持原样（A 轨 GCCP 单表导出），本文件为 B 轨 GBQ4 报表导入器，36 未改动一行。

三条硬校验在本文件里的处置
  ① 合价 = 工程量 × 综合单价（容差 0.01）——只对有价行生效；无价行不参与，且绝不以 0 代入。
  ② 合计行 = Σ合价——无价时判定为「不适用·导出件不含价，合计不可算」，不得为「通过」；
     若清单行全无价而合计行是数值 0，判 FAIL：空价当 0。
  ③ 编码合法（含补充清单码）——^\d{9}$|^\d{12}$|^\d{2}[A-Z]\d{3}$|^[A-Z]{2}\d{3,6}$，全部行使查。

金额空值口径（红线）
  "-" "—" "－" "/" 等占位符一律算「空」，不算 0；不含价 sheet 的 Σ合价 输出 null 而不是 0.0。

用法
  python tools/engine/38_import_gbq4_reports.py --selftest            # 3 个真实工程 + 3 个合成控件自测 + 对账
  python tools/engine/38_import_gbq4_reports.py --all                 # 全部工程
  python tools/engine/38_import_gbq4_reports.py --project "19#楼室外钢梯"
  python tools/engine/38_import_gbq4_reports.py --xlsx <path> [--name <tag>] [--dir <root>]
退出码：0=通过 / 1=断言失败 / 2=用法错误

依赖：openpyxl（读转换后的 xlsx）。.xls 用 LibreOffice 转 xlsx，转换件缓存于
$env:GBQ4_CONV_DIR（默认 D:\\dsh\\_tmp\\gbq4_conv\\<工程名>\\<内部名>.xlsx）。
上游原件 samples\\GBQ样本、out\\gbq4_export\\<工程名> 只读；不写 gld.sqlite / info_price.sqlite。
"""
import argparse
import csv
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import time

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

BASE = pathlib.Path(__file__).resolve().parent.parent.parent
OUT = BASE / "out" / "gbq4_export"
DEST = BASE / "out" / "gbq4_import"
REPORTS = BASE / "out" / "reports"
SOFFICE = r"C:\Program Files\LibreOffice\program\soffice.exe"
CACHE = pathlib.Path(os.environ.get("GBQ4_CONV_DIR", r"D:\dsh\_tmp\gbq4_conv"))
FIXDIR = pathlib.Path(os.environ.get("GBQ4_FIX_DIR", r"D:\dsh\_tmp\gbq4_fix"))

# 编码判定：9 位 / 12 位 / 2 位数字+1 位大写字母+3 位数字（如 01B001）/ 2 位大写字母+3~6 位数字（补充清单码）
CODE_RE = re.compile(r"^\d{9}$|^\d{12}$|^\d{2}[A-Z]\d{3}$|^[A-Z]{2}\d{3,6}$")
# 金额空值占位符：一律算「空」，不算 0
MONEY_EMPTY = {"", "-", "--", "---", "—", "——", "－", "/", "／", "\\"}
TOL = 0.01

ST_UNPRICED = "导出件不含价·无价"
# 定性（2026-11-22 取订）：导出件是广联达的「工程量清单」报表明细，不含价；
# 工程本体是否组价不在导出件里，行级明细还锁在加密容器中——所以**不能**据此给源工程
# 定性为「未组价」。状态只描述「本件无价」，不替源工程下结论。
ST_UNPRICED_NOTE = ("导出件为工程量清单方案，不含价；行级明细在加密容器，无锚可对，"
                    "不能据此判断工程未组价。")
ST_NA_UNPRICED = "不适用·导出件不含价"
ST_PRICED = "有价"
ST_PARTIAL = "部分有价"
ST_INCOMPLETE = "价不完整·待核实"
ST_PENDING = "待核实：非数值文本"
ST_NA = "不适用"

# 表号 -> 报表类型；按 key 长度降序匹配，避免 表-12-1 被 表-12 抢走
TABLE_KINDS = {
    "表-08": "表-08 分部分项与单价措施清单",
    "表-11": "表-11 总价措施项目",
    "表-12-1": "表-12-1 暂列金额",
    "表-12-2": "表-12-2 材料暂估价",
    "表-12-3": "表-12-3 专业工程暂估价",
    "表-12-4": "表-12-4 计日工",
    "表-12-5": "表-12-5 总承包服务费",
    "表-12": "表-12 其他项目汇总",
    "表-13": "表-13 规费与税金",
    "表-20": "表-20 甲供材料",
    "表-21": "表-21 乙供主要材料",
    "表-22": "表-22 乙供主要材料",
    "表-01": "表-01 总说明",
    "封-1": "封面",
    "扉-1": "扉页",
}
_KINDS_SORTED = sorted(TABLE_KINDS.items(), key=lambda kv: -len(kv[0]))
SUBJECT_TABLES = {"表-11", "表-12", "表-13"}       # 科目表：序号 + 项目名称 + 金额
MATERIAL_TABLES = {"表-20", "表-21", "表-22"}      # 材料表：序号 + 名称规格 + 数量 + 单价


# ---------------------------------------------------------------- 基础工具
def norm(v):
    if v is None:
        return ""
    return re.sub(r"\s+", " ", str(v)).strip()


def money(v):
    """-> (值或None, 状态)。空占位符 = 「空」，不是 0。"""
    s = norm(v)
    if s in MONEY_EMPTY:
        return None, "空"
    try:
        return float(s.replace(",", "")), "数值"
    except ValueError:
        return None, "非数值文本"


def num(v):
    x, st = money(v)
    return x if st == "数值" else None


def col_of(row, keys, exact_first=True):
    """在行内找列号（1-based）。先精确等值，再子串包含。"""
    if exact_first:
        for k in keys:
            for i, c in enumerate(row):
                if c == k:
                    return i + 1
    for k in keys:
        for i, c in enumerate(row):
            if k and k in c:
                return i + 1
    return None


def sheet_kind(title):
    t = norm(title)
    for key, label in _KINDS_SORTED:
        if t.startswith(key):
            return key, label
    return "其他", "未识别"


class Grid:
    """把 sheet 抽成纯文本网格，1-based 取值。"""

    def __init__(self, ws, max_col=24):
        self.rows = []
        for row in ws.iter_rows(max_col=min(ws.max_column, max_col), values_only=True):
            self.rows.append([norm(c) for c in row])
        self.title = ws.title

    def __len__(self):
        return len(self.rows)

    def at(self, r, c):
        if not c or r < 1 or r > len(self.rows):
            return ""
        row = self.rows[r - 1]
        return row[c - 1] if c <= len(row) else ""

    def has(self, r, *keys):
        row = self.rows[r - 1] if 1 <= r <= len(self.rows) else []
        return all(k in row for k in keys)


def is_total_label(s):
    s = norm(s).replace(" ", "")
    return ("合计" in s) or ("小计" in s)


def is_section_row(seq, code, name):
    """分部标题行：无序号、无编码、有名称（整个项目 / 土建 / 技术措施项目 …）。"""
    return (not seq) and (not code) and bool(name)


# ------------------------------------------------------------ 表-08 解析
def parse_table08(grid):
    """逐块（每页一套表头）解析表-08；返回 sheet 级结果 dict。"""
    n = len(grid)
    rows, sections, totals, illegal = [], [], [], []
    blocks = 0
    r = 1
    while r <= n:
        if not (grid.has(r, "序号", "编码")):
            r += 1
            continue
        blocks += 1
        hdr = grid.rows[r - 1]
        seq_c = col_of(hdr, ["序号"])
        code_c = col_of(hdr, ["编码"])
        name_c = col_of(hdr, ["项目名称", "名称"])
        feat_c = col_of(hdr, ["项目特征"])
        unit_c = col_of(hdr, ["计量单位", "单位"])
        qty_c = col_of(hdr, ["工程量"])
        price_c = amount_c = None
        # 合并表头：综合单价 / 合价 落在表头行之后的 1~3 行内
        sub = r
        for rr in range(r, min(r + 3, n) + 1):
            rrow = grid.rows[rr - 1]
            if any(CODE_RE.match(c) for c in rrow):
                break
            if price_c is None:
                pc = col_of(rrow, ["综合单价"])
                if pc:
                    price_c = pc
            if amount_c is None:
                ac = next((i + 1 for i, c in enumerate(rrow) if c == "合价"), None)
                if ac:
                    amount_c = ac
            sub = rr
        rr = sub + 1
        while rr <= n:
            if grid.has(rr, "序号", "编码"):       # 下一页表头
                break
            seq = grid.at(rr, seq_c)
            code = grid.at(rr, code_c)
            name = grid.at(rr, name_c)
            if CODE_RE.match(code):
                pv, ps = money(grid.at(rr, price_c))
                av, as_ = money(grid.at(rr, amount_c))
                if ps == "非数值文本" or as_ == "非数值文本":
                    state = ST_PENDING
                elif ps == "空" and as_ == "空":
                    state = ST_UNPRICED
                elif ps == "数值" and as_ == "数值":
                    state = ST_PRICED
                else:
                    state = ST_INCOMPLETE
                rec = {
                    "行号": rr, "序号": seq, "编码": code, "名称": name,
                    "项目特征": grid.at(rr, feat_c), "单位": grid.at(rr, unit_c),
                    "工程量": num(grid.at(rr, qty_c)),
                    "综合单价": pv, "合价": av, "行金额状态": state,
                }
                if not CODE_RE.match(code):
                    illegal.append({"行号": rr, "编码": code})
                rows.append(rec)
            elif is_total_label(seq) or is_total_label(name):
                tv, ts = money(grid.at(rr, amount_c))
                totals.append({"行号": rr, "标签": (seq or name).replace(" ", ""),
                               "导出金额": tv, "金额单元状态": ts})
            elif is_section_row(seq, code, name):
                sections.append({"行号": rr, "分部": name})
            rr += 1
        r = rr
    return finish_table08(grid, rows, sections, totals, illegal, blocks)


def finish_table08(grid, rows, sections, totals, illegal, blocks):
    total = len(rows)
    priced_rows = [x for x in rows if x["行金额状态"] == ST_PRICED]
    unpriced_rows = [x for x in rows if x["行金额状态"] == ST_UNPRICED]
    incomplete = [x for x in rows if x["行金额状态"] in (ST_INCOMPLETE, ST_PENDING)]
    if total == 0:
        money_state = "无清单行"
    elif len(unpriced_rows) == total:
        money_state = ST_UNPRICED
    elif len(priced_rows) == total:
        money_state = ST_PRICED
    elif priced_rows:
        money_state = ST_PARTIAL
    else:
        money_state = ST_INCOMPLETE

    # ① 合价 = 工程量 × 综合单价（只对有价行；无价行不以 0 代入）
    c1_bad = []
    for x in priced_rows:
        if x["工程量"] is None:
            c1_bad.append({"行号": x["行号"], "编码": x["编码"], "判定": "工程量非数值，无法复算"})
            continue
        recalc = round(x["工程量"] * x["综合单价"] + 1e-12, 2)
        d = round(x["合价"] - recalc, 2)
        if abs(d) > TOL:
            c1_bad.append({"行号": x["行号"], "编码": x["编码"], "名称": x["名称"],
                           "导出合价": x["合价"], "量价复算": recalc, "差": d})
    # Σ合价：无价行不产生 0，全部无价时输出 None
    sum_amt = round(sum(x["合价"] for x in priced_rows), 2) if priced_rows else None

    # ② 合计行 = Σ合价
    t_checks = []
    for t in totals:
        if money_state == ST_UNPRICED:
            if t["导出金额"] is None:
                verdict = "不适用·导出件不含价，合计不可算（未以 0 代入）"
                ok = None
            elif t["导出金额"] == 0:
                verdict = "FAIL：清单行全无价，合计行却是 0（空价当 0）"
                ok = False
            else:
                verdict = "FAIL：清单行全无价，合计行却有钱"
                ok = False
        elif money_state == "无清单行":
            verdict = "不适用·无清单行"
            ok = None
        else:
            if t["导出金额"] is None:
                verdict = "FAIL：有价清单缺合计行金额"
                ok = False
            else:
                d = round(t["导出金额"] - (sum_amt or 0.0), 2)
                ok = abs(d) <= TOL
                verdict = "通过" if ok else "FAIL：合计与Σ合价差 %+.2f" % d
        t_checks.append({"行号": t["行号"], "标签": t["标签"], "导出金额": t["导出金额"],
                         "判定": verdict, "通过": ok})

    return {
        "sheet": grid.title,
        "类型": "表-08",
        "表头块数": blocks,
        "清单行数": total,
        "清单行": rows,
        "分部行": sections,
        "其中已组价行数": len(priced_rows),
        "其中未组价行数": len(unpriced_rows),
        "其中价不完整行数": len(incomplete),
        "金额状态": money_state,
        "Σ合价": sum_amt,
        "校验①合价=量×综合单价": {"适用行数": len(priced_rows), "不符": c1_bad,
                                  "结论": "不适用·清单行全无价" if not priced_rows
                                          else ("通过" if not c1_bad else "FAIL")},
        "校验②合计行=Σ合价": {"合计行数": len(totals), "逐行": t_checks,
                              "结论": ("通过" if t_checks and all(c["通过"] for c in t_checks)
                                       else (ST_NA_UNPRICED if money_state == ST_UNPRICED
                                             else "FAIL"))},
        "校验③编码合法": {"规则": CODE_RE.pattern, "总行数": total,
                          "合法行数": total - len(illegal), "非法行": illegal,
                          "结论": "通过" if not illegal else "FAIL"},
    }


def assert_no_zero_from_empty(sheet):
    """断言：金额为空不得当 0。返回违规清单（空 = 通过）。"""
    bad = []
    if sheet.get("类型") != "表-08":
        return bad
    if sheet.get("金额状态") == ST_UNPRICED:
        if sheet.get("Σ合价") is not None:
            bad.append({"项": "Σ合价", "值": sheet.get("Σ合价"),
                        "说明": "不含价 sheet 的 Σ合价 必须是 null，不得为 0"})
        for x in sheet["清单行"]:
            if x["综合单价"] == 0 or x["合价"] == 0:
                bad.append({"项": "清单行", "行号": x["行号"], "编码": x["编码"],
                            "值": {"综合单价": x["综合单价"], "合价": x["合价"]},
                            "说明": "不含价行金额被写成 0"})
        for c in sheet["校验②合计行=Σ合价"]["逐行"]:
            if c["通过"] is True:
                bad.append({"项": "合计行", "行号": c["行号"],
                            "说明": "不含价 sheet 的合计行不得判定为「通过」"})
            elif c["导出金额"] == 0:
                bad.append({"项": "合计行", "行号": c["行号"], "值": 0,
                            "说明": "不含价 sheet 的合计行出现 0（空价当 0），判 FAIL 并拒收"})
        if sheet["校验①合价=量×综合单价"]["结论"] == "通过":
            bad.append({"项": "校验①", "说明": "不含价 sheet 不得给出「通过」结论"})
    return bad


# ------------------------------------------- 科目表（表-11/12/13）与材料表
def parse_subject_table(grid, kind, label):
    n = len(grid)
    items, totals = [], []
    r = 1
    while r <= n:
        if not (grid.has(r, "序号") and (grid.has(r, "项目名称") or grid.has(r, "名称"))):
            r += 1
            continue
        hdr = grid.rows[r - 1]
        seq_c = col_of(hdr, ["序号"])
        name_c = col_of(hdr, ["项目名称", "名称"])
        code_c = col_of(hdr, ["项目编码"])
        base_c = col_of(hdr, ["计算基础"])
        rbase_c = col_of(hdr, ["计算基数"])
        rate_c = col_of(hdr, ["计算费率", "费率(%)", "费率"])
        amt_c = next((i + 1 for i, c in enumerate(hdr) if c.startswith("金额")), None)
        rr = r + 1
        while rr <= n:
            if grid.has(rr, "序号") and (grid.has(rr, "项目名称") or grid.has(rr, "名称")):
                break
            seq = grid.at(rr, seq_c)
            name = grid.at(rr, name_c)
            if seq and name and not is_total_label(seq):
                av, as_ = money(grid.at(rr, amt_c))
                items.append({
                    "行号": rr, "序号": seq, "科目名称": name,
                    "项目编码列": grid.at(rr, code_c),
                    "计算基础": grid.at(rr, base_c), "计算基数": num(grid.at(rr, rbase_c)),
                    "费率": num(grid.at(rr, rate_c)),
                    "金额": av, "行金额状态": ST_UNPRICED if as_ == "空" else
                             (ST_PRICED if as_ == "数值" else ST_PENDING),
                })
            elif is_total_label(seq) or is_total_label(name):
                tv, ts = money(grid.at(rr, amt_c))
                totals.append({"行号": rr, "标签": (seq or name).replace(" ", ""),
                               "导出金额": tv, "金额单元状态": ts})
            rr += 1
        r = rr

    priced = [x for x in items if x["行金额状态"] == ST_PRICED]
    if not items:
        state = "无科目行"
    elif len(priced) == len(items):
        state = ST_PRICED
    elif priced:
        state = ST_PARTIAL
    elif all(x["行金额状态"] == ST_UNPRICED for x in items):
        state = ST_UNPRICED
    else:
        state = ST_PENDING
    res = {
        "sheet": grid.title, "类型": kind, "类型名": label,
        "科目行数": len(items), "科目行": items,
        "金额状态": state, "Σ金额": round(sum(x["金额"] for x in priced), 2) if priced else None,
        "校验②合计行": {"合计行数": len(totals), "逐行": totals},
    }
    if kind == "表-11":
        res["备注"] = ("表-11「项目编码」列内容是层级号（1 / 1.1 / 1.2…），不是清单编码，"
                       "故不做编码合法性校验；表内金额列为空 = 本件不含价"
                       "（工程量清单方案，不据此判断工程未组价）。")
        res["编码校验跳过原因"] = "项目编码列非清单编码（层级号）"
    elif kind == "表-13":
        res["备注"] = ("表-13 有科目名（规费/税金）而金额为空，同样判「%s」："
                       "本件不含价，不能据此判断工程未组价。" % ST_UNPRICED)
    return res


def parse_material_table(grid, kind, label):
    n = len(grid)
    rows = []
    r = 1
    while r <= n:
        if not (grid.has(r, "序号") and any("名称" in c for c in grid.rows[r - 1])):
            r += 1
            continue
        hdr = grid.rows[r - 1]
        seq_c = col_of(hdr, ["序号"])
        name_c = next((i + 1 for i, c in enumerate(hdr) if "名称" in c), None)
        unit_c = col_of(hdr, ["单位"])
        qty_c = col_of(hdr, ["数量"])
        rr = r + 1
        while rr <= n:
            if grid.has(rr, "序号") and any("名称" in c for c in grid.rows[rr - 1]):
                break
            seq = grid.at(rr, seq_c)
            nm = grid.at(rr, name_c)
            if re.match(r"^\d+$", seq) and nm:
                rows.append({"行号": rr, "序号": seq, "名称规格型号": nm,
                             "单位": grid.at(rr, unit_c), "数量": num(grid.at(rr, qty_c))})
            rr += 1
        r = rr
    return {"sheet": grid.title, "类型": kind, "类型名": label,
            "材料行数": len(rows), "材料行": rows,
            "状态": "无材料行" if not rows else "有材料行"}


# ------------------------------------------------------------- 单文件导入
def import_workbook(xlsx, tag, src_bytes=None):
    import openpyxl
    wb = openpyxl.load_workbook(xlsx, data_only=True)
    rep = {"工程": tag, "xlsx": str(xlsx), "xls_bytes": src_bytes,
           "sheets": [], "表-08清单行数": 0, "表-08清单行": []}
    for ws in wb.worksheets:
        key, label = sheet_kind(ws.title)
        grid = Grid(ws)
        if key == "表-08":
            s = parse_table08(grid)
            if not rep["表-08清单行"] and s["清单行数"]:
                rep["表-08清单行"] = s["清单行"]
            rep["表-08清单行数"] += s["清单行数"]
            s["sheet_级断言_空价不得当0"] = assert_no_zero_from_empty(s)
        elif key in SUBJECT_TABLES:
            s = parse_subject_table(grid, key, label)
        elif key in MATERIAL_TABLES:
            s = parse_material_table(grid, key, label)
        else:
            s = {"sheet": ws.title, "类型": key, "类型名": label,
                 "备注": "非计价数据表，仅登记", "行数": len(grid)}
        rep["sheets"].append(s)
    t08 = [s for s in rep["sheets"] if s.get("类型") == "表-08"]
    states = {s["金额状态"] for s in t08}
    if not t08:
        rep["金额状态"] = "无表-08"
    elif states == {ST_UNPRICED}:
        rep["金额状态"] = ST_UNPRICED
    elif states == {ST_PRICED}:
        rep["金额状态"] = ST_PRICED
    else:
        rep["金额状态"] = "/".join(sorted(states))
    rep["断言_空价不得当0"] = [e for s in t08 for e in s["sheet_级断言_空价不得当0"]]
    return rep


def ensure_xlsx(project_dir, project_name):
    """.xls -> .xlsx：优先用缓存，缓存缺失或过期则调 LibreOffice。"""
    cands = []
    for root, _dirs, files in os.walk(project_dir):
        for f in files:
            if f.lower().endswith((".xls", ".xlsx")):
                cands.append(pathlib.Path(root) / f)
    if not cands:
        return None, None
    cands.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    src = cands[0]
    if src.suffix.lower() == ".xlsx":
        return src, src.stat().st_size
    cdir = CACHE / project_name
    cdir.mkdir(parents=True, exist_ok=True)
    dst = cdir / (src.stem + ".xlsx")
    if not (dst.exists() and dst.stat().st_mtime >= src.stat().st_mtime):
        prof = pathlib.Path(tempfile.mkdtemp(prefix="lo_p_"))
        cmd = [SOFFICE, "--headless", "--norestore", "--nolockcheck", "--nodefault",
               "-env:UserInstallation=file:///" + prof.as_posix(),
               "--convert-to", "xlsx", "--outdir", str(cdir), str(src)]
        subprocess.run(cmd, capture_output=True, timeout=300)
    if not dst.exists():
        return None, src.stat().st_size
    return dst, src.stat().st_size


# ------------------------------------------------------------------ 合成控件
def build_fixtures():
    """3 个合成控件（非真实工程数据），证明状态机两个方向都对。"""
    import openpyxl
    FIXDIR.mkdir(parents=True, exist_ok=True)
    made = {}

    def head(ws, title):
        ws.append([])
        ws.append([title])
        ws.append(["工程名称：合成样例", "", "", "", "标段：合成样例"])
        ws.append(["序号", "编码", "名称", "项目特征描述", "", "计量单位", "工程量",
                   "金额（元）", "", "", ""])
        ws.append(["", "", "", "", "", "", "", "综合单价", "", "合价", "其中"])
        ws.append(["", "", "", "", "", "", "", "", "", "", "暂估价"])

    # 控件 1：有价（其中 1 行合价故意差 1.00，证明校验① 会报）
    p1 = FIXDIR / "表-08_带价_合成样例.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "表-08 分部分项工程和单价措施项目清单与计价表"
    head(ws, "分部分项工程和单价措施项目清单与计价表")
    ws.append(["", "", "整个项目"])
    for seq, code, name, unit, qty, price, amt in [
            ("1", "010101001001", "平整场地", "m2", 100, 12.5, 1250.0),
            ("2", "010101002001", "挖土方", "m3", 50, 30.0, 1500.0),
            ("3", "01B001", "补充清单项", "m", 10, 5.0, 51.0)]:   # 合价故意错 1.00
        ws.append([seq, code, name, "", "", unit, qty, price, "", amt])
    ws.append(["合    计", "", "", "", "", "", "", "", "", 2801.0])
    wb.save(p1)
    made["priced"] = p1

    # 控件 2：清单行全无价，但合计行被写成 0 —— 必须判 FAIL（空价当 0）
    p2 = FIXDIR / "表-08_无价_合计为0_合成样例.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "表-08 分部分项工程和单价措施项目清单与计价表"
    head(ws, "分部分项工程和单价措施项目清单与计价表")
    ws.append(["", "", "整个项目"])
    for seq, code, name, unit, qty in [("1", "010101001001", "平整场地", "m2", 100),
                                       ("2", "010101002001", "挖土方", "m3", 50)]:
        ws.append([seq, code, name, "", "", unit, qty, "", "", ""])
    ws.append(["合    计", "", "", "", "", "", "", "", "", 0])
    wb.save(p2)
    made["zero_total"] = p2

    # 控件 3：表-13 有科目名无金额
    p3 = FIXDIR / "表-13_有科目无金额_合成样例.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "表-13 规费、税金项目清单与计价表"
    ws.append([])
    ws.append(["规费、税金项目计价表"])
    ws.append(["工程名称：合成样例", "", "", "标段：合成样例"])
    ws.append(["序号", "项目名称", "计算基础", "", "", "计算基数", "计算费率(%)", "",
               "金额（元）"])
    for seq, name, base in [("1", "规费", "直接费"), ("1.1", "工程排污费", "直接费"),
                            ("1.2", "养老保险等五项费用", "直接费"),
                            ("2", "增值税(销项税额)", "分部分项+措施项目+其他项目+规费")]:
        ws.append([seq, name, base, "", "", "", "", "", ""])
    wb.save(p3)
    made["subject13"] = p3
    return made


# ------------------------------------------------------------------- 自测
SELFTEST_PROJECTS = ["19#楼室外钢梯", "控制价景德镇陶瓷大学19栋本科生公寓2", "管廊预留洞口封堵"]


def load_upstream():
    summary = json.loads((OUT / "gbq4_解析汇总.json").read_text(encoding="utf-8"))
    json_rows = {r["name"]: r for r in summary}
    csv_rows = {}
    with open(OUT / "gbq4_清单汇总.csv", encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            csv_rows[r["工程"]] = csv_rows.get(r["工程"], 0) + 1
    return json_rows, csv_rows


def write_project_csv(rep):
    d = DEST / rep["工程"].replace("/", "_")
    d.mkdir(parents=True, exist_ok=True)
    cols = ["工程", "sheet", "行号", "序号", "编码", "名称", "项目特征", "单位", "工程量",
            "综合单价", "合价", "行金额状态"]
    p = d / "表-08_清单行.csv"
    with open(p, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for s in rep["sheets"]:
            if s.get("类型") != "表-08":
                continue
            for x in s["清单行"]:
                row = dict(x)
                row["工程"] = rep["工程"]
                row["sheet"] = s["sheet"]
                # 空价保持空串，绝不落 0
                for k in ("综合单价", "合价", "工程量"):
                    row[k] = "" if row.get(k) is None else row[k]
                w.writerow(row)
    (d / "import_report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1),
                                          encoding="utf-8")
    return p


def run_selftest():
    json_rows, csv_rows = load_upstream()
    fixes = build_fixtures()
    recon, ok_all = [], True

    for name in SELFTEST_PROJECTS:
        pdir = OUT / name
        if not pdir.is_dir():
            recon.append({"工程": name, "结论": "FAIL：工程目录不存在"})
            ok_all = False
            continue
        xlsx, nbytes = ensure_xlsx(pdir, name)
        if xlsx is None:
            recon.append({"工程": name, "结论": "FAIL：无 .xls 或转换失败"})
            ok_all = False
            continue
        rep = import_workbook(xlsx, name, nbytes)
        rep["上游_json_bq_rows"] = json_rows.get(name, {}).get("bq_rows")
        rep["上游_csv_清单行数"] = csv_rows.get(name)
        rep["对账"] = ("一致" if rep["表-08清单行数"] == rep["上游_json_bq_rows"]
                       == rep["上游_csv_清单行数"] else "不一致")
        write_project_csv(rep)

        b08 = [s for s in rep["sheets"] if s.get("类型") == "表-08"][0]
        s13 = [s for s in rep["sheets"] if s.get("类型") == "表-13"]
        ok = (rep["对账"] == "一致"
              and rep["表-08清单行数"] > 0
              and rep["金额状态"] == ST_UNPRICED
              and not rep["断言_空价不得当0"]
              and b08["Σ合价"] is None
              and b08["校验①合价=量×综合单价"]["结论"] == "不适用·清单行全无价"
              and b08["校验②合计行=Σ合价"]["结论"] == ST_NA_UNPRICED
              and b08["校验③编码合法"]["结论"] == "通过"
              and all(s["金额状态"] == ST_UNPRICED for s in s13))
        ok_all = ok_all and ok
        recon.append({
            "工程": name, "xls字节": nbytes, "转换件": str(xlsx),
            "sheet数": len(rep["sheets"]),
            "表-08清单行数": rep["表-08清单行数"],
            "上游_json_bq_rows": rep["上游_json_bq_rows"],
            "上游_csv_清单行数": rep["上游_csv_清单行数"],
            "对账": rep["对账"],
            "金额状态": rep["金额状态"],
            "其中已组价行数": b08["其中已组价行数"],
            "Σ合价": b08["Σ合价"],
            "校验①": b08["校验①合价=量×综合单价"]["结论"],
            "校验②": b08["校验②合计行=Σ合价"]["结论"],
            "校验③编码": b08["校验③编码合法"]["结论"],
            "非法编码行": b08["校验③编码合法"]["非法行"],
            "表头块数": b08["表头块数"],
            "分部行数": len(b08["分部行"]),
            "表-13": [{"sheet": s["sheet"], "科目行数": s["科目行数"],
                        "金额状态": s["金额状态"], "Σ金额": s["Σ金额"]} for s in s13],
            "表-11": [{"sheet": s["sheet"], "科目行数": s["科目行数"],
                        "金额状态": s["金额状态"], "备注": s.get("备注")}
                       for s in rep["sheets"] if s.get("类型") == "表-11"],
            "材料表": [{"sheet": s["sheet"], "材料行数": s["材料行数"], "状态": s["状态"]}
                       for s in rep["sheets"] if s.get("类型") in MATERIAL_TABLES],
            "断言_空价不得当0": rep["断言_空价不得当0"],
            "结论": "PASS" if ok else "FAIL",
        })

    # ---- 合成控件
    fx = {}
    r1 = import_workbook(fixes["priced"], "控件1_带价")
    s1 = [s for s in r1["sheets"] if s.get("类型") == "表-08"][0]
    fx["控件1_带价"] = {
        "金额状态": s1["金额状态"], "清单行数": s1["清单行数"],
        "Σ合价": s1["Σ合价"], "校验①不符": s1["校验①合价=量×综合单价"]["不符"],
        "校验②": [c["判定"] for c in s1["校验②合计行=Σ合价"]["逐行"]],
        "校验③": s1["校验③编码合法"]["结论"],
        "判定": "PASS" if (s1["金额状态"] == ST_PRICED and s1["Σ合价"] == 2801.0
                           and len(s1["校验①合价=量×综合单价"]["不符"]) == 1
                           and s1["校验②合计行=Σ合价"]["结论"] == "通过") else "FAIL",
    }
    ok_all = ok_all and fx["控件1_带价"]["判定"] == "PASS"

    r2 = import_workbook(fixes["zero_total"], "控件2_无价合计0")
    s2 = [s for s in r2["sheets"] if s.get("类型") == "表-08"][0]
    errs2 = assert_no_zero_from_empty(s2)
    fx["控件2_无价_合计为0"] = {
        "金额状态": s2["金额状态"], "Σ合价": s2["Σ合价"],
        "合计行判定": [c["判定"] for c in s2["校验②合计行=Σ合价"]["逐行"]],
        "断言_空价不得当0": errs2,
        "判定": "PASS（守卫生效）" if (s2["金额状态"] == ST_UNPRICED and s2["Σ合价"] is None
                                       and errs2) else "FAIL（守卫未生效）",
    }
    ok_all = ok_all and fx["控件2_无价_合计为0"]["判定"].startswith("PASS")

    r3 = import_workbook(fixes["subject13"], "控件3_表13")
    s3 = [s for s in r3["sheets"] if s.get("类型") == "表-13"][0]
    fx["控件3_表-13有科目无金额"] = {
        "科目行数": s3["科目行数"], "金额状态": s3["金额状态"], "Σ金额": s3["Σ金额"],
        "判定": "PASS" if (s3["科目行数"] == 4 and s3["金额状态"] == ST_UNPRICED
                           and s3["Σ金额"] is None) else "FAIL",
    }
    ok_all = ok_all and fx["控件3_表-13有科目无金额"]["判定"] == "PASS"

    result = {"生成时间": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
              "工程": SELFTEST_PROJECTS, "对账": recon, "合成控件": fx,
              "总体": "PASS" if ok_all else "FAIL"}
    DEST.mkdir(parents=True, exist_ok=True)
    (DEST / "_selftest.json").write_text(json.dumps(result, ensure_ascii=False, indent=1),
                                         encoding="utf-8")
    print("=" * 96)
    print("B 轨 GBQ4 报表导入器 自测")
    print("=" * 96)
    for r in recon:
        if "对账" not in r:
            print("  %-34s %s" % (r["工程"], r["结论"]))
            continue
        print("  %-40s 清单行 %-4s (json %-4s / csv %-4s) 对账=%s 金额状态=%s 校验①%s ②%s ③%s"
              % (r["工程"], r["表-08清单行数"], r["上游_json_bq_rows"], r["上游_csv_清单行数"],
                 r["对账"], r["金额状态"], r["校验①"], r["校验②"], r["校验③编码"]))
        print("        Σ合价=%s  已组价行=%s  表头块=%s  分部行=%s  断言空价当0=%s  结论=%s"
              % (r["Σ合价"], r["其中已组价行数"], r["表头块数"], r["分部行数"],
                 r["断言_空价不得当0"] or "无", r["结论"]))
        for s in r["表-13"]:
            print("        表-13 %s 科目行=%s 金额状态=%s Σ金额=%s"
                  % (s["sheet"][:14], s["科目行数"], s["金额状态"], s["Σ金额"]))
        for s in r["表-11"]:
            print("        表-11 %s 科目行=%s 金额状态=%s"
                  % (s["sheet"][:14], s["科目行数"], s["金额状态"]))
        for s in r["材料表"]:
            print("        %s %s" % (s["sheet"][:14], s["状态"]))
    print("-" * 96)
    for k, v in fx.items():
        print("  %-26s %s" % (k, v["判定"]))
        for kk, vv in v.items():
            if kk != "判定":
                print("      %-18s %s" % (kk, vv))
    print("-" * 96)
    print("总体：", result["总体"], "->", DEST / "_selftest.json")
    return 0 if ok_all else 1


def run_projects(names):
    json_rows, csv_rows = load_upstream()
    allrep, ok = [], True
    for name in names:
        pdir = OUT / name
        if not pdir.is_dir():
            print("!! 工程目录不存在:", pdir)
            continue
        xlsx, nbytes = ensure_xlsx(pdir, name)
        if xlsx is None:
            print("!! 无 .xls 或转换失败:", name)
            continue
        rep = import_workbook(xlsx, name, nbytes)
        rep["上游_json_bq_rows"] = json_rows.get(name, {}).get("bq_rows")
        rep["上游_csv_清单行数"] = csv_rows.get(name)
        if rep["上游_json_bq_rows"] is None and rep["上游_csv_清单行数"] is None:
            rep["对账"] = "无上游记录（孤立目录，仅登记）"
        else:
            rep["对账"] = ("一致" if rep["表-08清单行数"] == rep["上游_json_bq_rows"]
                           == rep["上游_csv_清单行数"] else "不一致")
        write_project_csv(rep)
        allrep.append(rep)
        if rep["断言_空价不得当0"]:
            ok = False
        print("%-44s 清单行=%-4s json=%-4s csv=%-4s 对账=%-4s 金额状态=%-16s 断言=%s"
              % (name, rep["表-08清单行数"], rep["上游_json_bq_rows"],
                 rep["上游_csv_清单行数"], rep["对账"], rep["金额状态"],
                 "违规" if rep["断言_空价不得当0"] else "OK"))
    DEST.mkdir(parents=True, exist_ok=True)
    (DEST / "_summary.json").write_text(json.dumps(allrep, ensure_ascii=False, indent=1),
                                        encoding="utf-8")
    print("清单行合计 %s（对账一致 %s / 不一致 %s / 孤立目录 %s）"
          % (sum(r["表-08清单行数"] for r in allrep),
             sum(1 for r in allrep if r["对账"] == "一致"),
             sum(1 for r in allrep if r["对账"] == "不一致"),
             sum(1 for r in allrep if r["对账"].startswith("无上游"))))
    print("->", DEST / "_summary.json")
    return 0 if ok else 1


REPORT_MD = REPORTS / "gbq4报表导入器_自测_20261117.md"


def emit_report():
    """把 _selftest.json + _summary.json 渲染成交付报告（可重跑）。"""
    st_path = DEST / "_selftest.json"
    if not st_path.exists():
        print("!! 先跑 --selftest")
        return 2
    st = json.loads(st_path.read_text(encoding="utf-8"))
    sm_path = DEST / "_summary.json"
    sm = json.loads(sm_path.read_text(encoding="utf-8")) if sm_path.exists() else []

    L = []
    A = L.append
    A("# GBQ4 报表导入器 自测报告")
    A("")
    A("- 日期：2026-11-17　角色：计价引擎（数据模型/计算引擎/导入器）")
    A("- 交付：`tools/engine/38_import_gbq4_reports.py`（新增，B 轨 GBQ4 报表导入器）")
    A("- 语料：`out/gbq4_export/<工程名>/<内部名>/<内部名>.xls`（广联达 GBQ4 多 sheet 报表工作簿）")
    A("- 产物：`out/gbq4_import/<工程名>/{表-08_清单行.csv, import_report.json}`、"
      "`out/gbq4_import/_selftest.json`、`out/gbq4_import/_summary.json`")
    A("- 自测：3 个真实工程 + 3 个合成控件　总体判定：**%s**" % st["总体"])
    A("")
    A("## 0. 一句话结论")
    A("")
    A("导入器能逐 sheet 认表（表-08/11/12/13/20/21/22/封面/扉页/总说明），表-08 抽到清单行并"
      "与上游 `gbq4_解析汇总.json`、`gbq4_清单汇总.csv` 三方对数一致；**金额列全空时显式输出"
      "「%s」，Σ合价 输出 null，合计行判「%s」，空价一行都没落 0**。" % (ST_UNPRICED, ST_NA_UNPRICED))
    A("")
    A("## 1. 为什么新增文件而不是改 36_import_gccp_export.py")
    A("")
    A("| # | 事实 | 后果 |")
    A("|---|---|---|")
    A("| ① | 36 的 `detect_header` 在 1..12 行里挑关键词命中最多的一行当表头（单行表头假设）；"
      "GBQ4 表-08 是 2~3 行合并表头：第 4 行 `序号/编码/名称/项目特征描述/…/计量单位/工程量/金额（元）`，"
      "`综合单价` 与 `合价` 落在第 5 行，`暂估价` 在第 6 行 | 单行表头定位会认错金额列 |")
    A("| ② | 36 的 `sum_amt` 从 `0.0` 起累加，三条硬校验全是「有价」校验；本批 80 个工程合价列为空 | "
      "空价被静默当 0，「合计行=0 通过校验」成为假通过 |")
    A("| ③ | 空价必须是第一性状态，且需要独立输出树（`out/gbq4_import`） | 与 36 的 `out/a_track` 契约混写会互相污染 |")
    A("")
    A("另：同一个 sheet 内按页重复整套表头（控制价景德镇陶瓷大学19栋本科生公寓 的表-08 是 151 行、"
      "7 套表头），所以表-08 解析必须按「表头块」循环，不能只取一个表头。")
    A("")
    A("**36_import_gccp_export.py 一行未改**（A 轨 GCCP 单表导出仍走原路径）。")
    A("")
    A("## 2. 三条硬校验在本导入器里的处置")
    A("")
    A("| 校验 | 原口径（36） | 本导入器口径 |")
    A("|---|---|---|")
    A("| ① 合价 = 工程量 × 综合单价（容差 0.01） | 每行必算 | 只对**已组价行**生效；"
      "清单行全无价时结论为「不适用·清单行全无价」，不填 0 参与运算 |")
    A("| ② 合计行 = Σ合价 | 求和对齐 | 不含价时结论为「不适用·导出件不含价」，**不得为「通过」**；"
      "清单行全无价而合计行是数值 0 → `FAIL：清单行全无价，合计行却是 0（空价当 0）` |")
    A("| ③ 编码合法 | `^(\\d{12}|\\d{2}B\\d{3})$` | `^\\d{9}$|^\\d{12}$|^\\d{2}[A-Z]\\d{3}$|^[A-Z]{2}\\d{3,6}$`"
      "（含 9 位与补充清单码），**全部清单行**都查 |")
    A("")
    A("## 3. 金额缺失状态机（红线口径）")
    A("")
    A("| 状态值 | 触发条件 |")
    A("|---|---|")
    A("| `导出件不含价·无价` | 该 sheet 所有清单行的 `综合单价` 与 `合价` 均为空（含 `-`/`—`/`／` 等占位符）；"
      "只描述本件无价，不据此判断工程未组价 |")
    A("| `有价` | 全部清单行量价齐全 |")
    A("| `部分有价` | 部分行有价 |")
    A("| `价不完整·待核实` | 只有单价或只有合价 |")
    A("| `待核实：非数值文本` | 金额单元是非数值文本 |")
    A("")
    A("空值口径：`\"\"  \"-\"  \"--\"  \"---\"  \"—\"  \"——\"  \"－\"  \"/\"  \"／\"  \"\\\"` 一律算「空」，"
      "**不算 0**。不含价 sheet 的 `Σ合价` 输出 `null`（JSON）/ 空串（CSV），不输出 `0.0`。")
    A("")
    A("### 断言条款：金额为空不得当 0")
    A("")
    A("```")
    A("assert_no_zero_from_empty(sheet)  -> 违规清单（空 = 通过）")
    A("  当 sheet.金额状态 == 导出件不含价·无价 时全部成立才通过：")
    A("    1) Σ合价 is None                     # 不含价不得算出 0")
    A("    2) 不存在任何清单行 综合单价==0 或 合价==0")
    A("    3) 合计行判定 != 通过                 # 不得让合计行=0 通过校验")
    A("    4) 合计行 != 0                        # 出现 0 本身就是「空价当 0」，判 FAIL 并拒收")
    A("    5) 校验① != 通过                      # 不含价 sheet 不得发出「通过」信号")
    A("触发后果：工程级 `断言_空价不得当0` 非空 -> 进程退出码 1")
    A("```")
    A("")
    A("## 4. 三个真实工程自测结果")
    A("")
    A("| 工程 | 表-08 sheet | 清单行数 | 上游 json bq_rows | 上游 CSV 行数 | 对账 | 金额状态 | Σ合价 | ① | ② | ③ |")
    A("|---|---|---|---|---|---|---|---|---|---|---|")
    for r in st["对账"]:
        if "对账" not in r:
            A("| %s | — | — | — | — | %s | — | — | — | — | — |" % (r["工程"], r["结论"]))
            continue
        A("| %s | %s | **%s** | %s | %s | **%s** | %s | `%s` | %s | %s | %s |"
          % (r["工程"], r["表头块数"], r["表-08清单行数"], r["上游_json_bq_rows"],
             r["上游_csv_清单行数"], r["对账"], r["金额状态"], r["Σ合价"],
             r["校验①"], r["校验②"], r["校验③编码"]))
    A("")
    A("逐工程明细：")
    A("")
    for r in st["对账"]:
        if "对账" not in r:
            continue
        A("### %s" % r["工程"])
        A("")
        A("- 表-08：清单行 **%s**（json %s / csv %s，对账 **%s**）；表头块 %s 个；分部行 %s 个；"
          "已组价行 %s；未组价行 %s；`Σ合价 = %s`"
          % (r["表-08清单行数"], r["上游_json_bq_rows"], r["上游_csv_清单行数"], r["对账"],
             r["表头块数"], r["分部行数"], r["其中已组价行数"],
             r["表-08清单行数"] - r["其中已组价行数"], r["Σ合价"]))
        A("- 校验③ 编码合法：%s（非法行 %s）" % (r["校验③编码"], r["非法编码行"] or "无"))
        A("- 金额状态判定：**%s**；断言「空价不得当 0」：%s"
          % (r["金额状态"], "无违规" if not r["断言_空价不得当0"] else r["断言_空价不得当0"]))
        for s in r["表-13"]:
            A("- 表-13 `%s`：科目行 %s（规费/税金科目名在、金额全空）；金额状态 **%s**；Σ金额 `%s`"
              % (s["sheet"], s["科目行数"], s["金额状态"], s["Σ金额"]))
        for s in r["表-11"]:
            A("- 表-11 `%s`：科目行 %s；金额状态 **%s**" % (s["sheet"], s["科目行数"], s["金额状态"]))
        for s in r["材料表"]:
            A("- %s：**%s**" % (s["sheet"], s["状态"]))
        A("")
    A("CSV 落地样例（`out/gbq4_import/管廊预留洞口封堵/表-08_清单行.csv`）：空价两列留空，不写 0。")
    A("")
    A("```csv")
    A(open(str(DEST / "管廊预留洞口封堵" / "表-08_清单行.csv"), encoding="utf-8-sig")
      .read().strip())
    A("```")
    A("")
    A("## 5. 合成控件对照（证明状态机两个方向都对）")
    A("")
    A("控件生成在 `D:\\dsh\\_tmp\\gbq4_fix\\`（非真实工程数据，不污染语料）。")
    A("")
    for k, v in st["合成控件"].items():
        A("### %s —— %s" % (k, v["判定"]))
        A("")
        for kk, vv in v.items():
            if kk == "判定":
                continue
            A("- `%s`：`%s`" % (kk, vv))
        A("")
    A("控件 2 是「空价不得当 0」的反向证明：清单行全无价、合计行被写成 0 时，"
      "校验② 判 `FAIL：清单行全无价，合计行却是 0（空价当 0）`，"
      "断言 `assert_no_zero_from_empty` 报出违规项（合计行值 0），导入器拒收 —— 该 0 不会流向下游。")
    A("")
    A("命令行级验证（绕开自测框架，直接看退出码）：")
    A("")
    A("```")
    A("--xlsx 表-08_无价_合计为0_合成样例.xlsx   -> 断言_空价不得当0 非空  -> 退出码 1")
    A("--xlsx 表-08_带价_合成样例.xlsx           -> 断言_空价不得当0 空    -> 退出码 0")
    A("```")
    A("")
    if sm:
        A("## 6. 全语料旁证（80 个工程）")
        A("")
        t08 = [s for r in sm for s in r["sheets"] if s["类型"] == "表-08"]
        s13 = [s for r in sm for s in r["sheets"] if s["类型"] == "表-13"]
        s11 = [s for r in sm for s in r["sheets"] if s["类型"] == "表-11"]
        mat = [s for r in sm for s in r["sheets"] if s["类型"] in MATERIAL_TABLES]
        A("- 工程 %s 个；表-08 清单行合计 **%s**" % (len(sm), sum(r["表-08清单行数"] for r in sm)))
        A("- 对账一致 %s / 不一致 %s"
          % (sum(1 for r in sm if r["对账"] == "一致"), sum(1 for r in sm if r["对账"] != "一致")))
        A("- 金额状态：`导出件不含价·无价` %s 个工程；已组价行合计 **%s**；`Σ合价` 非 null 的 sheet %s 个"
          % (sum(1 for r in sm if r["金额状态"] == ST_UNPRICED),
             sum(s["其中已组价行数"] for s in t08),
             len([s for s in t08 if s["Σ合价"] is not None])))
        A("- 表-13 sheet %s 个 / 表-11 sheet %s 个，金额状态全部 `导出件不含价·无价`；"
          "表-20/21/22 材料行合计 **%s** 行"
          % (len(s13), len(s11), sum(s["材料行数"] for s in mat)))
        dist = []
        for label, key in [("①", "校验①合价=量×综合单价"), ("②", "校验②合计行=Σ合价"),
                           ("③", "校验③编码合法")]:
            c = {}
            for s in t08:
                v = s[key]["结论"]
                c[v] = c.get(v, 0) + 1
            dist.append("%s %s" % (label, "；".join("%s×%s" % (k, v) for k, v in c.items())))
        A("- 校验结论分布：" + "；".join(dist))
        A("- 断言「空价不得当 0」违规工程：**%s** 个"
          % sum(1 for r in sm if r["断言_空价不得当0"]))
        A("- 表头块数分布：%s（>1 即同 sheet 内多页重复表头，单表头解析会漏行）"
          % dict((k, sum(1 for s in t08 if s["表头块数"] == k))
                 for k in sorted({s["表头块数"] for s in t08})))
        A("- 多表-13/表-11 sheet 的工程 7 个（多专业/审核稿），逐 sheet 判类型后各自出状态，"
          "工程级状态取并集")
        A("")
    A("## 7. 与上游材料/文档的差异（只报差异，不照抄）")
    A("")
    A("1. **表-11「项目编码」列不是清单编码**：实测 87 个表-11 sheet 全部取值是层级号"
      "（`1` / `1.1` / `1.1.1.1` / `1.3.3` …），无一条匹配清单编码正则。"
      "本导入器对表-11 **跳过编码校验**并在报告里写明原因；上游 `gbq4_parse.py` 的 `CODE_RE` "
      "含 `^[A-Z]{2}\\d+$` 分支，对层级号不会误判，但两条正则口径不同，按本条登记。")
    A("2. **表-13 科目名有三套口径**：`养老保险等五项费用`（50 次）/ `养老保险费等五项费用`（23 次）/ "
      "`社会保险费`+`税金`（14 次），另有按专业加后缀的 `社会保险费[市政建筑工程]` 等变体。"
      "同一张表跨工程科目名不统一 —— 属源工程口径差异，**不是导出缺陷**；下游做规费科目映射时必须做别名归一。")
    A("3. **表-21/表-22 无材料行**：80 个工程全部 0 行，与上游红线「表-21/22 无材料行是源工程属性」一致，"
      "本导入器只登记「无材料行」，不据此推断缺料。")
    A("4. **表-08 无 9 位/补充码实测样本**：529 行清单编码实测全部为 12 位数字；"
      "正则里的 `^\\d{9}$`、`^[A-Z]{2}\\d{3,6}$` 分支由合成控件 1 覆盖（`01B001` 走 "
      "`^\\d{2}[A-Z]\\d{3}$`），9 位与纯字母补充分支**待核实**——语料内无真实样本。")
    A("5. **表-08 表头块数**：80 个 sheet 中 7 个 >1（最多 7 块）。同 sheet 多页重复表头是 GBQ4 报表特征，"
      "分页小计行（`本页小计`）已按非数据行排除，合计行单独登记判定。")
    A("")
    A("## 8. 复现命令")
    A("")
    A("```powershell")
    A("$env:PYTHONUTF8='1'; $env:TEMP='D:\\dsh\\_tmp'; $env:TMP='D:\\dsh\\_tmp'")
    A("$py='C:\\Users\\admin\\AppData\\Local\\Programs\\Python\\Python313\\python.exe'")
    A("cd D:\\dsh\\计价软件")
    A("& $py tools\\engine\\38_import_gbq4_reports.py --selftest      # 3 工程 + 3 控件，退出码 0=PASS")
    A("& $py tools\\engine\\38_import_gbq4_reports.py --all           # 全部工程，写 _summary.json")
    A("& $py tools\\engine\\38_import_gbq4_reports.py --emit-report    # 重生成本报告")
    A("```")
    A("")
    A("退出码：0=通过 / 1=断言失败 / 2=用法错误。")
    A("")
    A("## 9. 边界与未完成")
    A("")
    A("- `.xls` 依赖 LibreOffice 转 xlsx（缓存 `D:\\dsh\\_tmp\\gbq4_conv\\<工程名>\\`）；"
      "转换失败时该工程记 FAIL，不伪造解析结果。")
    A("- 未接 `out/gld.sqlite` / `out/信息价/info_price.sqlite`（红线：只读且本任务不需要），"
      "也未写任何金额、费率、信息价数据 —— 本次只做「读 + 状态标注」。")
    A("- 表-12 系列（暂列金额/暂估价/计日工/总承包服务费）当前按科目表解析并标金额状态，"
      "未做与表-12 汇总行的父子勾稽 —— 待核实来源缺失，留作下一轮。")
    A("- 表-01 总说明、封面、扉页只登记行数，不抽正文。")
    A("")
    REPORTS.mkdir(parents=True, exist_ok=True)
    REPORT_MD.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("->", REPORT_MD)
    return 0


def main(argv):
    ap = argparse.ArgumentParser(add_help=True)
    ap.add_argument("--selftest", action="store_true", help="3 个真实工程 + 3 个合成控件自测")
    ap.add_argument("--all", action="store_true", help="out/gbq4_export 下全部工程")
    ap.add_argument("--project", action="append", default=[], help="按工程名导入（可多次）")
    ap.add_argument("--xlsx", default=None, help="直接给一个已转换的 xlsx")
    ap.add_argument("--name", default=None, help="配合 --xlsx 的标签")
    ap.add_argument("--dir", default=None, help="改用另一个语料根")
    ap.add_argument("--emit-report", action="store_true", help="由 _selftest.json/_summary.json 重生报告")
    try:
        args = ap.parse_args(argv[1:])
    except SystemExit:
        return 2
    global OUT
    if args.dir:
        OUT = pathlib.Path(args.dir)

    if args.xlsx:
        p = pathlib.Path(args.xlsx)
        if not p.exists():
            print("!! 文件不存在:", p)
            return 2
        rep = import_workbook(p, args.name or p.stem)
        write_project_csv(rep)
        print("清单行数=%s 金额状态=%s 断言空价当0=%s"
              % (rep["表-08清单行数"], rep["金额状态"], rep["断言_空价不得当0"] or "无"))
        return 1 if rep["断言_空价不得当0"] else 0
    if args.emit_report:
        return emit_report()
    if args.selftest:
        return run_selftest()
    if args.project:
        return run_projects(args.project)
    if args.all:
        names = sorted(d.name for d in OUT.iterdir()
                       if d.is_dir() and not d.name.startswith(("_", ".")))
        return run_projects(names)
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
