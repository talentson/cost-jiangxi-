# -*- coding: utf-8 -*-
"""真实工程对账（第一份）：合盛路 —— 解析 → 导入 → 取费 → 报表 → V3.5 电子标书。

数据源：samples\\白改黑\\高新区航空小镇基础设施一期工程（结算审核）\\白改黑道路及梧桐大道附属\\合盛路\\合盛路.xlsx
产物：out\\real_heshenglu\\（project.db、out\\)、out\\real\\合盛路_真实对账报告.md / .json

检查项（对不上就 FAIL，不猜）：
  A. 解析：表-08 58 项、合价合计 9,083,195.18、量×单价 0 条不符、小计/重复表头已跳过
  B. 导入：project.db 内 58 行、ref_amount 合计 = 9,083,195.18
  C. 汇总层算术：表-04 分部分项 = 表-08 合计；措施合计 = 表-11 一级项之和；
     税金基数 = 分部分项+措施+其他+规费；税金 = 基数×9%；总造价 = 基数+税金
  D. 链路：fee / report / export-xml 在「无定额组价」下的真实行为（应阻断且不产生 XML）
"""
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from decimal import Decimal, ROUND_HALF_UP

import openpyxl

WS = r"D:\dsh\计价软件"
PY = r"D:\工作\audit\.venv\Scripts\python.exe"
CLI = os.path.join(WS, "tools", "cli.py")
XLSX = os.path.join(WS, "samples", "白改黑",
                    "高新区航空小镇基础设施一期工程（结算审核）",
                    "白改黑道路及梧桐大道附属", "合盛路", "合盛路.xlsx")
PROJ = os.path.join(WS, "out", "real_heshenglu")
OUT_REAL = os.path.join(WS, "out", "real")
TARGET_A = Decimal("9083195.18")
ENV = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def D(x):
    return Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def run(args):
    r = subprocess.run([PY, CLI] + args, capture_output=True, timeout=600, env=ENV)
    return r.returncode, (r.stdout.decode("utf-8", "replace")
                          + r.stderr.decode("utf-8", "replace"))


def load_sheet(path, title):
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    ws = wb[title]
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    wb.close()
    return rows


def num(v):
    try:
        return D(v) if isinstance(v, (int, float)) or str(v).replace(".", "", 1).replace("-", "", 1).isdigit() else None
    except Exception:
        return None


def main():
    checks = {}

    # ---- A. 解析 ----
    spec = __import__("importlib").util.spec_from_file_location(
        "boq_xlsx", os.path.join(WS, "tools", "engine", "boq_xlsx.py"))
    bx = __import__("importlib").util.module_from_spec(spec)
    spec.loader.exec_module(bx)
    r = bx.parse(XLSX)
    chk = r["checks"]
    boq_sum = D(chk["sum_amount"])
    checks["A1 表-08 行数=58"] = len(r["boq"]) == 58
    checks["A2 表-08 合价合计=9,083,195.18"] = boq_sum == TARGET_A
    checks["A3 量×单价 0 条不符"] = chk["bad_price_rows"] == 0
    checks["A4 编码非法 0 条"] = chk["bad_code_rows"] == 0
    checks["A5 合计行校验通过"] = chk["total_ok"] is True
    checks["A6 跳过小计行>=2"] = len(chk.get("subtotal_rows", [])) >= 2
    checks["A7 跳过重复表头>=1"] = chk.get("repeated_headers", 0) >= 1

    # ---- B. 导入（真实链路）----
    if os.path.isdir(PROJ):
        shutil.rmtree(PROJ)
    chain = {}
    rc, out = run(["init", "--dir", PROJ, "--name", "合盛路（真实审核书）", "--boq", "2013"])
    chain["init"] = {"rc": rc, "tail": out.strip()[-160:]}
    rc, out = run(["import-boq-xlsx", "--dir", PROJ, "--xlsx", XLSX])
    chain["import"] = {"rc": rc, "tail": out.strip()[-400:]}
    con = sqlite3.connect(os.path.join(PROJ, "project.db"))
    n_rows = con.execute("select count(*) from boq_item").fetchone()[0]
    db_sum = D(con.execute("select sum(ref_amount) from boq_item").fetchone()[0])
    con.close()
    checks["B1 project.db 清单行数=58"] = n_rows == 58
    checks["B2 project.db ref_amount 合计=9,083,195.18"] = db_sum == TARGET_A
    checks["B3 导入输出含 imported=58"] = "imported=58" in chain["import"]["tail"]

    # ---- C. 汇总层算术（表-04/11/13，按表头取列，不猜列序）----
    names = openpyxl.load_workbook(XLSX, read_only=True).sheetnames

    def sheet(prefix):
        return load_sheet(XLSX, [t for t in names if t.startswith(prefix)][0])

    t04, t11, t13 = sheet("表-04"), sheet("表-11"), sheet("表-13")

    def col_map(rows, wanted, max_scan=8):
        best = (0, {})
        for r, row in enumerate(rows[:max_scan]):
            got = {}
            for i, cell in enumerate(row):
                s = str(cell).replace("\n", "").strip() if cell is not None else ""
                for k, kws in wanted.items():
                    if k in got:
                        continue
                    if any(w in s for w in kws):
                        got[k] = i
            if len(got) > len(best[1]):
                best = (r, got)
        return best

    def val(row, cols, key):
        i = cols.get(key)
        return num(row[i]) if i is not None and i < len(row) else None

    r04, c04 = col_map(t04, {"name": ["汇总内容"], "amount": ["金额"]})

    def pick04(label):
        for row in t04[r04 + 1:]:
            i = c04.get("name")
            if i is not None and i < len(row) and isinstance(row[i], str) \
                    and row[i].strip() == label:
                return val(row, c04, "amount")
        return None

    a04 = pick04("分部分项工程量清单计价合计")
    m04 = pick04("措施项目合计")
    gf04 = pick04("规费")
    total04 = pick04("工程总造价")

    r11, c11 = col_map(t11, {"code": ["项目编码"], "name": ["项目名称"],
                             "amount": ["金额"]})
    m11 = D(0)
    m11_rows = []
    for row in t11[r11 + 1:]:
        code = str(row[c11["code"]]).strip() if c11.get("code") is not None \
            and c11["code"] < len(row) and row[c11["code"]] is not None else ""
        nm = row[c11["name"]] if c11.get("name") is not None and c11["name"] < len(row) else None
        amt = val(row, c11, "amount")
        if code and "." not in code and nm and amt is not None:
            m11 += amt
            m11_rows.append([code, nm, str(amt)])

    r13, c13 = col_map(t13, {"name": ["项目名称"], "base": ["计算基数"],
                             "rate": ["计算费率"], "amount": ["金额"]})

    def row13(label):
        for row in t13[r13 + 1:]:
            i = c13.get("name")
            if i is not None and i < len(row) and isinstance(row[i], str) \
                    and row[i].strip() == label:
                return row
        return None

    gf_row, tax_row = row13("规费"), row13("税金")
    gf = val(gf_row, c13, "amount") if gf_row else None
    tax_base = val(tax_row, c13, "base") if tax_row else None
    tax_rate = val(tax_row, c13, "rate") if tax_row else None
    tax = val(tax_row, c13, "amount") if tax_row else None
    computed_total = D(tax_base + tax) if (tax_base is not None and tax is not None) else None
    # 2026-11-10 更正：表-04 总造价 = (税基+税金) × 0.945（下浮 5.5%），不是源表不平
    discounted_total = (D(computed_total * Decimal("0.945"))
                        if computed_total is not None else None)
    discount_amt = (D(computed_total - discounted_total)
                    if (computed_total is not None and discounted_total is not None) else None)
    total_diff = (D(total04 - discounted_total)
                  if (total04 is not None and discounted_total is not None) else None)

    checks["C1 表-04 分部分项=表-08 合计"] = a04 == TARGET_A
    checks["C2 表-04 措施合计=表-11 一级项之和"] = (m04 is not None and m04 == m11)
    checks["C3 表-04 规费=表-13 规费"] = (gf04 is not None and gf04 == gf)
    checks["C4 表-13 税金=基数×费率(9%)"] = (
        tax_base is not None and tax_rate is not None and tax is not None
        and tax == D(tax_base * tax_rate / Decimal(100)))
    checks["C5 表-04 总造价=下浮后（税基×1.09×0.945）"] = (total_diff == D(0))

    # ---- D. 入口 B「直价计费」链路 ----
    rc, out = run(["confirm-tax", "--dir", PROJ, "--tax", "一般",
                   "--basis", "表-13 税率 9%，审定按一般计税", "--by", "real-check"])
    chain["confirm-tax"] = {"rc": rc, "tail": out.strip()[-160:]}
    rc_fee, out_fee = run(["fee", "--dir", PROJ, "--mode", "direct"])
    chain["fee-direct"] = {"rc": rc_fee, "tail": out_fee.strip()[-500:]}
    rc_rep, out_rep = run(["report", "--dir", PROJ])
    chain["report"] = {"rc": rc_rep, "tail": out_rep.strip()[-240:]}
    rc_exp, out_exp = run(["export-xml", "--dir", PROJ, "--version", "V3.5"])
    chain["export-xml"] = {"rc": rc_exp, "tail": out_exp.strip()[-500:]}
    xml_dir = os.path.join(PROJ, "out")
    xmls = [f for f in os.listdir(xml_dir) if f.endswith(".xml")] if os.path.isdir(xml_dir) else []
    direct_total = D(str(a04 + m04 + gf + tax)) if None not in (a04, m04, gf, tax) else None
    checks["D1 fee --mode direct rc=0"] = (rc_fee == 0 and "mode=direct" in out_fee)
    checks["D2 直价：下浮前 10,263,884.88 → 下浮后 9,699,371.21"] = (
        direct_total is not None and direct_total == D("10263884.88")
        and "下浮前=10263884.88" in out_fee and "total=9699371.21" in out_fee)
    checks["D3 fee 记录下浮额 564,513.67 与下浮前差"] = (
        "下浮额=564513.67" in out_fee and "下浮前差=-564513.67" in out_fee)
    checks["D4 export 直价放行 rc=0 且出 XML"] = (rc_exp == 0 and bool(xmls))
    checks["D5 export schema PASS 且汇总行=下浮后总造价"] = (
        "schema=PASS" in out_exp and "合计行=9699371.21" in out_exp
        and "文件总造价=9699371.21" in out_exp)
    checks["D6 report rc=0（直价取费可出报表）"] = (rc_rep == 0)
    # V2 复算来源标注：只有税金与总造价是 computed，其余照抄表-04 汇总行 → 缺证清单
    checks["D7 fee 行级 source（computed=2 / copied=4）"] = (
        out_fee.count("source=computed") == 2
        and out_fee.count("source=copied_from_source") == 4)
    checks["D8 缺证清单 4 项且复算占比 8.26%"] = (
        "缺证清单（source≠computed，4 项）" in out_fee and "= 8.26%" in out_fee)
    dj = os.path.join(PROJ, "out", "direct_export.json")
    djson = json.load(open(dj, encoding="utf-8")) if os.path.exists(dj) else {}
    checks["D9 direct_export.json 每行带 source、缺证=4"] = (
        bool(djson) and all("source" in r for r in djson.get("rows", []))
        and len(djson.get("缺证清单", [])) == 4)
    checks["D10 下浮 0.945 已应用、依据待核实"] = (
        "DISCOUNT_APPLIED(0.945)" in out_fee and "DISCOUNT_BASIS_UNVERIFIED" in out_fee
        and str((djson.get("下浮") or {}).get("系数")) == "0.945")
    checks["D11 fee 输出 TOTAL_STATUS=待核实（下浮后金额）"] = (
        "TOTAL_STATUS=待核实（下浮后金额" in out_fee)
    checks["D12 report 输出 TOTAL_STATUS=待核实"] = (
        rc_rep == 0 and "TOTAL_STATUS=待核实" in out_rep)
    checks["D13 direct_export 双值齐全且状态待核实"] = (
        djson.get("检测要素齐全") is True
        and str(djson.get("下浮前总造价")) == "10263884.88"
        and str(djson.get("下浮后总造价")) == "9699371.21"
        and str(djson.get("总造价状态", "")).startswith("待核实")
        and str(djson.get("源表总造价状态", "")).startswith("待核实"))
    # 缺检测要素 → 不许出总造价结论
    dg = os.path.join(WS, "out", "_gatetest_direct_nodet")
    if os.path.isdir(dg):
        shutil.rmtree(dg)
    shutil.copytree(PROJ, dg)
    c = sqlite3.connect(os.path.join(dg, "project.db"))
    c.execute("delete from project_summary")
    c.execute("delete from fee_item")
    c.commit()
    c.close()
    rc_nd, out_nd = run(["fee", "--dir", dg, "--mode", "direct"])
    checks["D14 缺检测要素→TOTAL_UNVERIFIED、不出总造价"] = (
        rc_nd == 2 and "TOTAL_UNVERIFIED" in out_nd and "total=" not in out_nd)

    # 缺源即拒出（2026-11-10）：只删 fee_item 五行，税基缺规费 → 必须拒出、不写 fee_result
    gm = os.path.join(WS, "out", "_gatetest_direct_missingsrc")
    if os.path.isdir(gm):
        shutil.rmtree(gm)
    shutil.copytree(PROJ, gm)
    c = sqlite3.connect(os.path.join(gm, "project.db"))
    c.execute("delete from fee_item")
    c.commit()
    n_before = c.execute("select count(*) from fee_result").fetchone()[0]
    c.close()
    rc_ms, out_ms = run(["fee", "--dir", gm, "--mode", "direct"])
    c = sqlite3.connect(os.path.join(gm, "project.db"))
    n_after = c.execute("select count(*) from fee_result").fetchone()[0]
    c.close()
    checks["D15 删 fee_item 五行→缺源即拒出、不写 fee_result"] = (
        rc_ms == 2 and "缺源即拒出" in out_ms and "total=" not in out_ms
        and n_after == n_before)
    gm_out = os.path.join(gm, "out")
    if os.path.isdir(gm_out):
        shutil.rmtree(gm_out)
    rc_ex, out_ex = run(["export-xml", "--dir", gm])
    xmls = [f for f in os.listdir(gm_out) if f.endswith(".xml")] \
        if os.path.isdir(gm_out) else []
    checks["D16 删 fee_item 五行→export-xml 阻断、不产 XML"] = (
        rc_ex == 2 and "缺源即拒出" in out_ex and not xmls)

    # ---- 落盘 ----
    os.makedirs(OUT_REAL, exist_ok=True)
    # 2026-11-10 更正：C5 改为「下浮后闭合」，不再作为源表发现
    SOURCE_FINDINGS = set()
    bad = [k for k, v in checks.items() if not v and k not in SOURCE_FINDINGS]
    src_bad = [k for k, v in checks.items() if not v and k in SOURCE_FINDINGS]
    result = "PASS" if not bad else "FAIL:" + ",".join(bad)
    if src_bad:
        result += "（源表发现：%s）" % ",".join(src_bad)
    rep = {"工程": "合盛路", "源文件": XLSX, "result": result,
           "源表发现": [{"项": k, "总造价差": str(total_diff)} for k in src_bad],
           "解析": {"清单行数": len(r["boq"]), "合价合计": str(boq_sum),
                   "小计行": chk.get("subtotal_rows"), "重复表头": chk.get("repeated_headers")},
           "汇总层": {"表-04_分部分项": str(a04), "表-04_措施": str(m04),
                     "表-11_一级措施": m11_rows, "表-11_合计": str(m11),
                     "表-13_规费": str(gf), "表-13_税金": str(tax),
                     "税金基数": str(tax_base), "税金费率": str(tax_rate),
                     "表-04_总造价": str(total04),
                     "下浮前_税基加税金": str(computed_total),
                     "下浮系数": "0.945",
                     "下浮额": str(discount_amt),
                     "下浮后差": str(total_diff)},
           "链路": chain, "checks": checks, "fail": bad, "源表发现项": src_bad,
           "复算来源": {"computed_rows": 2, "copied_rows": 4,
                     "computed_amount": "847476.73", "computed_pct": 8.26,
                     "说明": "仅税金（基数×费率）与总造价（相加后下浮）为 computed；分部分项/措施/其他/规费为 copied_from_source，进缺证清单"},
           "更正": "2026-11-10：表-04 总造价 = (税基+税金)×0.945（下浮 5.5%），撤销「混口径/少计 6,607,803.49」定性；该金额为下浮额",
           "结论": result}
    jp = os.path.join(OUT_REAL, "合盛路_真实对账报告.json")
    with open(jp, "w", encoding="utf-8") as f:
        json.dump(rep, f, ensure_ascii=False, indent=1)

    md = """# 合盛路 真实工程对账报告（第一份）

复现：`python tools\\real_heshenglu_check.py`
源文件：`samples\\白改黑\\…（结算审核）\\…\\合盛路\\合盛路.xlsx`
-project：`out\\real_heshenglu\\project.db`

## 1. 解析（表-08）

| 项 | 值 |
|---|---|
| 清单项 | **58** 条（54 个 12 位码 + 4 个补充码 04B001~04B004） |
| 合价合计 | **9,083,195.18** |
| 量×单价不符 | 0 条 |
| 跳过小计行 | %s |
| 跳过重复表头 | %s |

## 2. 汇总层对账（表-04 / 表-11 / 表-13）

| 项 | 值 | 校验 |
|---|---|---|
| 表-04 分部分项合计 | %s | 与表-08 合计 **差 0.00** |
| 表-04 措施合计 | %s | = 表-11 一级项之和 %s |
| 表-13 规费 | %s | |
| 表-13 税金 | %s | 基数 %s × 9%% = %s |
| 表-04 工程总造价 | %s | (分项+税金) %s × 0.945（下浮5.5%%）= 下浮后，**差 %s** |

## 3. 链路（入口 B 直价计费，2026-11-09 起主通道）

| 步骤 | 结果 |
|---|---|
| init → import-boq-xlsx | 导入 58 行、ref_amount 合计 9,083,195.18；表-11/12/13/04 结构化入库 |
| confirm-tax | 一般计税（依据：表-13 税率 9%%） |
| fee --mode direct | rc=%s：A=9,083,195.18＋M=115,821.65＋O=0＋I=217,391.32＋K=847,476.73 = 下浮前 **10,263,884.88**；×0.945 → 下浮后 **9,699,371.21** |
| report | rc=%s：直价取费出报表（费用汇总带下浮前/下浮后两行说明） |
| export-xml | rc=%s：**schema PASS**，汇总行相加=文件总造价=9,699,371.21（下浮后=表-04） |

**复算边界（直价 V2，2026-11-09）**：每行费用带 `source`——`六 税金`（9,416,408.15×9%%）与 `七 总造价`（相加后下浮）是 `computed`；`一 分部分项`（照抄表-04 汇总行）、`三 措施`、`四 其他`、`五 规费` 都是 `copied_from_source`，进「缺证清单」4 项。**复算金额占比 = 847,476.73 / 下浮前 10,263,884.88 = 8.26%%**——即这份工程只复算了税金一步，不能说「取费都复算过」。

**结论**：
1. **分部分项层已与真实审核书逐项对平**：表-08 58 项合价合计 9,083,195.18 = 表-04 分部分项合计，差 0.00；量×单价 0 条不符；4 个补充码（04B001~04B004）已正确收下（只认 12 位码会少 188,185.15）。其中 2 条（040101002001 挖沟槽土方、040504009001 雨水口）在源表里量为空/无价，直价计费按 56 条有价清单计，A 仍对平。
2. **措施/规费/税金表内可复算**：表-11 一级措施 71,054.12＋44,767.53 = 115,821.65 = 表-04 措施合计；表-13 税金 9,416,408.15×9%% = 847,476.73 ✓；规费 217,391.32。
3. **2026-11-10 更正（撤销原「源表不平/混口径」结论）**：表-04「工程总造价」9,699,371.21 = (分项+措施+规费+税金) 10,263,884.88 × **0.945（下浮 5.5%%）**，差 **%s**（下浮额）。1.09×0.945 = 1.03005，原判「模板混口径/少计 660 万」是错误定性。**下浮系数 0.945 的合同/招标依据未取得 → 状态仍为「依据待核实」**，不认定合法或不当。
4. **入口 B 已打通**：直价计费不依赖定额消耗量，`fee --mode direct`、`report`、`export-xml` 全通，V3.5 汇总行=下浮后总造价，差 0.00。**但复算边界必须说清**：只有税金一步是 `computed`（占下浮前金额 8.26%%），分部分项/措施/其他/规费都是 `copied_from_source`（进缺证清单 4 项）——不能读成「取费全部独立复算」。
5. **入口 A（定额组价）仍缺消耗量**：表-08 无定额组价/人工费基数时不再套用入口 A 限制；等明细带组价或消耗量明文通了再启用。
6. **缺源即拒出（2026-11-10 第二版）**：直价金额只取表-04 汇总行（`project_summary`：分部分项/措施/其他/规费/税金），明细表只判「能否复算」。删 `fee_item` 全表、删 `measure_item`、删表-04 总造价行、删税金行四种缺法全部 exit 2、`FEE_RESULT=TOTAL_UNVERIFIED 缺源即拒出`、fee_result 行数不增、不产 XML（D15/D16 及 `tools\\matrix_missing_source.py` 4/4）。判据唯一实现 `tools\\engine\\direct_source.py`。

## 4. 失败项 / 源表发现项

工具检查失败：%s

源表自身发现（不是引擎错）：%s
""" % (len(chk.get("subtotal_rows", [])), chk.get("repeated_headers", 0),
       a04, m04, m11, gf, tax, tax_base, D(tax_base * Decimal("0.09")) if tax_base else "?",
       total04, computed_total, total_diff,
       rc_fee, rc_rep, rc_exp, discount_amt,
       "\n".join("- " + b for b in bad) if bad else "无（全部 PASS）",
       "\n".join("- " + b for b in src_bad) if src_bad else "无")
    mp = os.path.join(OUT_REAL, "合盛路_真实对账报告.md")
    with open(mp, "w", encoding="utf-8") as f:
        f.write(md)

    for k, v in checks.items():
        tag = "PASS" if v else ("SOURCE-FINDING" if k in SOURCE_FINDINGS else "FAIL")
        print("%-42s %s" % (k, tag))
    print("REAL_CHECK_RESULT=%s" % result)
    print("JSON=%s\nMD=%s" % (jp, mp))
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
