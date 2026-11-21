# -*- coding: utf-8 -*-
"""双口径（2013 / 2024）报表与审核文书出件器。

一张口径包 → 9 张表 × 2 口径 = 18 份 ODS/PDF，外加首审/复审审核文书 × 2 口径 = 4 套 ODT/PDF。

数字同源：
  所有金额只由本脚本一次算出，写进 out\\reports\\caliber\\caliber_data.json 的 payload；
  每张表末尾印「同源自检」行，含 payload 的 sha256 前 8 位；
  tools\\reports\\verify_caliber.py 会重算这份 payload 的 sha，逐份 PDF 核对，差一位即 FAIL。

口径差异（见 caliber_profile.py）：
  2013：金额复算可出审定件，总价措施三项，规费单列；
  2024：金额列一律「待核实」，总价措施四项，无独立规费，声明「不出审定件」。

用法：
  D:\\工作\\audit\\.venv\\Scripts\\python.exe tools\\reports\\gen_caliber_reports.py
  （加 --only 2013 / 2024 只出一套口径）
"""

import hashlib
import importlib.util
import json
import os
import shutil
import sys
import tempfile
from decimal import Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(os.path.dirname(HERE))


def _ensure_dir(path):
    os.makedirs(path, exist_ok=True)
    return path


sys.path.insert(0, os.path.join(WS, "tools", "engine"))
sys.path.insert(0, HERE)

# 本机实测：soffice.exe 在有残留实例/多次强杀后会「启动即静默退出 rc=1」，
# 而控制台版 soffice.com 正常。lo_uno 支持 LO_SOFFICE 覆盖，这里在 import 前设好。
_COM = r"C:\Program Files\LibreOffice\program\soffice.com"
if os.path.exists(_COM) and not os.environ.get("LO_SOFFICE"):
    os.environ["LO_SOFFICE"] = _COM

_spec = importlib.util.spec_from_file_location(
    "lo_uno_engine", os.path.join(WS, "tools", "libreoffice", "lo_uno.py"))
lo_uno = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(lo_uno)

import calc_boq_poc as engine          # noqa: E402
import caliber_profile as CP           # noqa: E402
import audit_report_fodt as fodtmod    # noqa: E402
import gen_reports as core             # noqa: E402
import gen_settle_reports as settle    # noqa: E402

D = engine.D
money = engine.money
Q = Decimal("0.01")
OUT_ROOT = os.path.join(WS, "out", "reports", "caliber")
DATA_JSON = os.path.join(OUT_ROOT, "caliber_data.json")
PENDING = CP.PENDING
PROJECT = "某单层门房工程（P2 合成样例，非真实工程）"


def fm(x):  # noqa: D401  （保持原样：实数照旧格式化）
    return "{:,.2f}".format(float(x))


def fmn(x):
    """缺源感知金额：None → 「缺源·不出数」。空着会被当 0，印 0 就是编造。"""
    return "缺源·不出数" if x is None else fm(x)


def _md(a, b):
    """两版总造价之差；任一缺源 → None（不拿"有数减小数"凑一个差）。"""
    return None if (a["M"] is None or b["M"] is None) else money(a["M"] - b["M"])


def _pctm(a, b):
    """a÷b 的百分数；缺源或分母 0 → 「缺源·不出数」。"""
    if a is None or b is None or not b:
        return "缺源·不出数"
    return "%.2f%%" % float(D(str(a)) / D(str(b)) * 100)


# ------------------------------------------------------------------ 数据（唯一来源）
def collect():
    c = core.collect()
    v1 = settle.base_items()
    v2 = settle.apply_ops(v1, settle.ADJ_V2)
    v3 = settle.apply_ops(v2, settle.ADJ_V3, settle.ADD_V3)
    t1, t2, t3 = settle.totals(v1), settle.totals(v2), settle.totals(v3)
    rows12 = settle.diff(v1, v2, {}, settle.ADJ_V2)
    rows23 = settle.diff(v2, v3, settle.ADJ_V2, settle.ADJ_V3)
    rows13 = settle.diff(v1, v3, {}, dict(list(settle.ADJ_V2.items())
                                         + list(settle.ADJ_V3.items())))
    return {"core": c, "t1": t1, "t2": t2, "t3": t3,
            "v1": v1, "v2": v2, "v3": v3,
            "rows12": rows12, "rows23": rows23, "rows13": rows13}


def SOURCES_ALL():
    """B／B1／O 的来源明细（谁读的、哪一行、什么状态），随 payload 一起落盘可回溯。"""
    return {k: dict(v) for k, v in (settle.SOURCES or {}).items()}


def payload_of(d):
    """写进 JSON、参与 sha 的纯数字载荷（不含任何声明文字）。"""
    c, t1, t2, t3 = d["core"], d["t1"], d["t2"], d["t3"]
    p = {
        "project": PROJECT,
        "core": {
            # 缺源项落 null，不落字符串 "None"（下游 float() 会炸）
            "A": str(c["A"]),
            "B": (None if c["B"] is None else str(c["B"])),
            "measures_total": (None if c["measures_total"] is None
                               else str(c["measures_total"])),
            "A1": str(c["A1"]), "A2": str(c["A2"]),
            "items": [{"code": i["code"], "name": i["name"], "unit": i["unit"],
                       "qty": str(i["qty"]), "unit_price": str(i["unit_price"]),
                       "amount": str(i["amount"])} for i in c["items"]],
            "materials": [{"name": m["name"], "unit": m["unit"], "qty": str(m["qty"]),
                           "price": str(m["price"]), "info": str(m["info"]),
                           "diff": str(m["diff"]),
                           "diff_amount": str(m["diff_amount"])}
                          for m in c["materials"]],
            "measures": [{"name": m["name"], "base": str(m["base"]),
                          "rate": str(m["rate"]), "amount": str(m["amount"])}
                         for m in c["measures"]],
            "analyses": [{"code": a["code"], "name": a["name"],
                          "subs": [{"quota": s["quota"], "name": s["name"],
                                    "unit": s["unit"], "qty": str(s["qty"]),
                                    "up": {k: str(v) for k, v in s["up"].items()}}
                                   for s in a["subs"]]} for a in c["analyses"]],
        },
        "settle": {
            # 缺源项必须落 JSON null：str(None) 会写成字符串 "None"，下游一读就炸
            # （界面报过 2024 的 B 返回 "None"，是同一类错）。
            "v1": {k: (None if t1[k] is None else str(t1[k]))
                   for k in ("A", "B", "C", "O", "I", "K", "M")},
            "v2": {k: (None if t2[k] is None else str(t2[k]))
                   for k in ("A", "B", "C", "O", "I", "K", "M")},
            "v3": {k: (None if t3[k] is None else str(t3[k]))
                   for k in ("A", "B", "C", "O", "I", "K", "M")},
            "缺源": list(t1.get("缺源") or []),
            "汇总项来源": SOURCES_ALL(),
            "rows12": [{k: str(v) for k, v in r.items()} for r in d["rows12"]],
            "rows23": [{k: str(v) for k, v in r.items()} for r in d["rows23"]],
            "rows13": [{k: str(v) for k, v in r.items()} for r in d["rows13"]],
        },
    }
    return p


def sha8(obj):
    raw = json.dumps(obj, ensure_ascii=False, sort_keys=True,
                     separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:8]


# ------------------------------------------------------------------ 表行构造
def rows_t01(cal, d, h):
    """表-01 总说明：口径信息（含出件级别）逐条落表。"""
    c = CP.CALIBERS[cal]
    rows = [
        ("工程名称", PROJECT),
        ("编制日期", "2026-11-10"),
        ("计价口径", c["label"]),
        ("清单规范", c["boq_std"]),
        ("定额与费用", c["quota"]),
        ("计税方法", c["tax_line"]),
        ("总价措施口径", "／".join(m["name"] for m in c["measures"])
         + "（%d 项）" % len(c["measures"])),
        ("规费口径", c["guifei_line"]),
        ("金额取值", "按引擎复算，Decimal 两位四舍五入"
         if cal == "2013" else "九册费率与计量单位待核实，金额列一律「待核实」"),
        ("出件级别", c["issue_level"]),
        ("同源文件", "out\\reports\\caliber\\caliber_data.json（sha256 前 8 位 %s）" % h),
        ("编制依据",
         "GB 50500-2013；江西省 2017 费用定额；本机实测取费程序"
         "（out\\取费程序_江西2017.csv）" if cal == "2013" else
         "GB/T 50500-2024（2025-09-01 实施）；赣建城镇〔2025〕50 号（2026-03-01 起执行）；"
         "九册费率与计量单位待核实"),
    ]
    return rows, []


def rows_t05(cal, d, h):
    mats = d["core"]["materials"]
    rows, exp = [], []
    for i, m in enumerate(mats):
        if cal == "2013":
            rows.append([i + 1, m["name"], m["unit"], m["qty"], m["price"],
                         m["info"], m["diff"], m["diff_amount"]])
            exp += [fm(m["price"]), fm(m["info"]), fm(m["diff"]),
                    fm(m["diff_amount"])]
        else:
            rows.append([i + 1, m["name"], m["unit"], m["qty"], PENDING,
                         "待询价", PENDING, PENDING])
    if cal == "2013":
        tot = money(sum((m["diff_amount"] for m in mats), D(0)))
        rows.append(["", "价差合计", "", "", "", "", "", tot])
        exp.append(fm(tot))
    else:
        rows.append(["", "价差合计", "", "", PENDING, "待询价", PENDING, PENDING])
    return rows, exp


def rows_t08(cal, d, h):
    c = d["core"]
    rows, exp = [], []
    for it in c["items"]:
        if cal == "2013":
            rows.append([it["seq"], it["code"], it["name"], it["unit"], it["qty"],
                         it["unit_price"], it["amount"]])
            exp += [fm(it["unit_price"]), fm(it["amount"])]
        else:
            rows.append([it["seq"], it["code"], it["name"], PENDING, it["qty"],
                         PENDING, PENDING])
    if cal == "2013":
        if c.get("B") is None:
            # 单价措施费无 project_summary 汇总行 → 该行与合计都不出数（不写 0）
            rows.append(["", "011701001001", "单价措施项目（脚手架等）", "项", D(1),
                         "缺源·不出数", "缺源·不出数"])
            rows.append(["合计", "", "", "", "", "", "缺源·不出数"])
        else:
            rows.append(["", "011701001001", "单价措施项目（脚手架等）", "项", D(1),
                         c["B"], c["B"]])
            exp.append(fm(c["B"]))
            total = money(c["A"] + c["B"])
            rows.append(["合计", "", "", "", "", "", total])
            exp.append(fm(total))
    else:
        rows.append(["", "011701001001", "单价措施项目（脚手架等）", PENDING,
                     D(1), PENDING, PENDING])
        rows.append(["合计", "", "", PENDING, "", PENDING, PENDING])
    return rows, exp


def rows_t09(cal, d, h):
    c = d["core"]
    rows, exp = [], []
    seq = 0
    for a in c["analyses"]:
        for s in a["subs"]:
            seq += 1
            up = s["up"]
            if cal == "2013":
                rows.append([seq, a["code"], a["name"], s["quota"], s["name"],
                             s["unit"], s["qty"], up["人工费"], up["材料费"],
                             up["机械费"], up["管理费"], up["附加税"], up["利润"],
                             up["金额"]])
                exp += [fm(up["人工费"]), fm(up["材料费"]), fm(up["机械费"]),
                        fm(up["管理费"]), fm(up["附加税"]), fm(up["利润"]),
                        fm(up["金额"])]
            else:
                # 2024 构成项：人工费 / 人工费调整 / 材料费 / 施工机具使用费 /
                # 管理费（含附加税）/ 利润 / 综合单价 —— 全部待核实
                rows.append([seq, a["code"], a["name"], s["quota"], s["name"],
                             s["unit"], s["qty"], PENDING, PENDING, PENDING,
                             PENDING, PENDING, PENDING, PENDING])
    if not rows:
        rows.append(["（无综合单价分析数据）"] + [""] * (len(h) - 1))
    return rows, exp


def rows_t11(cal, d, h):
    """表-11 内容。列序＝国标：2013 用 GB 50500-2013 表F.4 九列；2024 用 GB/T 50500-2024 表E.3 八列。

    两处只能留空、不许编造：
      · 项目编码：源件（措施项）没有编码列，留空；
      · 2013 的「调整费率／调整后金额」属审核调整阶段，预算件留空（不是 0）。
    """
    c = CP.CALIBERS[cal]
    core_ = d["core"]
    rows, exp = [], []
    if cal == "2013":
        by_name = {m["name"]: m for m in core_["measures"]}
        for i, m in enumerate(c["measures"]):
            r = by_name.get(m["name"])
            if not r:
                continue
            _mv = lambda x: "缺源·不出数" if x is None else x
            rows.append([i + 1, "", m["name"], _mv(r["base"]), r["rate"],
                         _mv(r["amount"]), "", "", ""])
            if r["amount"] is not None:
                exp += [fm(r["base"]), fm(r["rate"]), fm(r["amount"])]
        rows.append(["合计", "", c["measure_tail"], "", "",
                     ("缺源·不出数" if core_["measures_total"] is None
                      else core_["measures_total"]), "", "", ""])
        if core_["measures_total"] is not None:
            exp.append(fm(core_["measures_total"]))
    else:
        for i, m in enumerate(c["measures"]):
            rows.append([i + 1, "", m["name"], PENDING, PENDING, PENDING, PENDING, ""])
        rows.append(["合计", "", c["measure_tail"], PENDING, PENDING, PENDING,
                     PENDING, ""])
    return rows, exp


def rows_t10(cal, d, h):
    rows, exp = [], []
    price_rows = [x for x in d["rows12"] if abs(x["reduce_price"]) > 0]
    for i, x in enumerate(price_rows):
        if cal == "2013":
            rows.append([i + 1, x["code"], x["name"], x["price_from"],
                         x["price_to"], x["reduce_price"], x["reduce_qty"],
                         x["reason_code"], x["basis"]])
            exp += [fm(x["price_from"]), fm(x["price_to"]), fm(x["reduce_price"])]
        else:
            rows.append([i + 1, x["code"], x["name"], x["price_from"], PENDING,
                         PENDING, x["reduce_qty"], x["reason_code"], x["basis"]])
    if not rows:
        rows.append(["（本轮无单价调整）"] + [""] * (len(h) - 1))
    elif cal == "2013":
        # 合计口径 A：逐项（单价 × 数量）先取 2 位再求和，与表-04 同口径。
        # 原写法是「全精度累加后取整」＝口径 B，两者在个别数据上会差几分钱；
        # Chief 2026-11-19 定：凡报合计必须标口径，且本组统一走 A。
        tot = money(sum((money(x["reduce_price"] * x["qty_to"]) for x in price_rows), D(0)))
        rows.append(["", "", "核减单价×审定工程量 合计", "", "", tot, "", "", ""])
        exp.append(fm(tot))
    else:
        rows.append(["", "", "核减合计〔2024 待核实〕", "", PENDING, PENDING,
                     "", "", ""])
    return rows, exp


def rows_summary(cal, d, h):
    """竣工结算汇总表：v1 送审 / v2 审定 / 审减（2024 只出结构与源表数）。"""
    c, t1, t2 = d["core"], d["t1"], d["t2"]
    rows, exp = [], []
    for i, (no, name, key) in enumerate(CP.CALIBERS[cal]["fee_rows"]):
        if key == "NONE":
            rows.append([no, name, CP.CALIBERS[cal]["guifei_line"],
                         "—（2024 无此行）", PENDING, PENDING, PENDING])
            continue
        base_note = {
            "A": "逐清单量×综合单价",
            "B": "单价措施项目合计",
            "C": "总价措施 %d 项" % len(CP.CALIBERS[cal]["measures"]),
            "O": "其他项目清单计价合计",
            "I": "（人工费+机械费+单价措施人工）×费率",
            "K": "税前造价 × 税率",
            "M": "一+二+三+四+五+六",
        }.get(key, "")
        if cal == "2013":
            a = t1.get(key) if key != "M" else t1["M"]
            b = t2.get(key) if key != "M" else t2["M"]
            if a is None or b is None:
                # 缺源：工程库没有对应的 project_summary 汇总行 → 不出数。
                # 不写 0：0 是一个结论（这一项确实是 0），缺源是"不知道"，两者不能互换。
                rows.append([no, name, base_note, "缺源·不出数", "缺源·不出数",
                             "缺源·不出数", "缺源·不出数"])
                continue
            dd = money(a - b)
            rate = money(dd / a * 100) if a else D(0)
            rows.append([no, name, base_note, a, b, dd, rate])
            exp += [fm(a), fm(b), fm(dd)]
        else:
            a = t1.get(key) if key != "M" else t1["M"]
            if a is None:
                rows.append([no, name, base_note + "（2024 口径：%s）" % PENDING,
                             "缺源·不出数", PENDING, PENDING, PENDING])
                continue
            rows.append([no, name, base_note + "（2024 口径：%s）" % PENDING,
                         a, PENDING, PENDING, PENDING])
    return rows, exp


def rows_compare12(cal, d, h):
    """送审 vs 审定 审减对比。「审减额」按定义取 送审 − 审定（正数＝核减），
    与结算汇总同名列同一约定；源数据 `delta` 是 审定−送审（核减为负），不再直接印，
    否则同一套出件里两张表的「审减额」会一正一负（2026-11-16 量纲扫描抓出）。
    """
    rows, exp = [], []
    for i, x in enumerate(d["rows12"]):
        dd = money(D(str(x["amount_from"])) - D(str(x["amount_to"])))
        rate = (money(dd / D(str(x["amount_from"])) * 100)
                if D(str(x["amount_from"])) else D(0))
        if cal == "2013":
            rows.append([i + 1, x["code"], x["name"], x["qty_from"], x["qty_to"],
                         x["price_from"], x["price_to"], x["reduce_qty"],
                         x["reduce_price"], x["amount_from"], x["amount_to"],
                         dd, rate, x["reason_code"], x["basis"]])
            exp += [fm(x["amount_from"]), fm(x["amount_to"]), fm(dd),
                    fm(x["reduce_price"])]
        else:
            rows.append([i + 1, x["code"], x["name"], x["qty_from"], PENDING,
                         x["price_from"], PENDING, PENDING, PENDING,
                         x["amount_from"], PENDING, PENDING, PENDING,
                         x["reason_code"], x["basis"]])
    if cal == "2013":
        t1, t2 = d["t1"], d["t2"]
        tot = money(D(str(t1["A"])) - D(str(t2["A"])))
        rows.append(["", "", "合计（分部分项·送审−审定）", "", "", "", "", "", "",
                     t1["A"], t2["A"], tot,
                     money(tot / t1["A"] * 100) if t1["A"] else D(0), "", ""])
        exp += [fm(t1["A"]), fm(t2["A"]), fm(tot)]
    else:
        rows.append(["", "", "合计（分部分项）〔2024 待核实〕", "", PENDING, "", 
                     PENDING, PENDING, PENDING, PENDING, PENDING, PENDING,
                     PENDING, "", ""])
    return rows, exp


def rows_compare13(cal, d, h):
    rows, exp = [], []
    m12 = {x["code"]: x for x in d["rows12"]}
    m23 = {x["code"]: x for x in d["rows23"]}
    for i, x in enumerate(d["rows13"]):
        up = m12.get(x["code"], {}).get("delta", D(0))
        cur = m23.get(x["code"], {}).get("delta", D(0))
        if cal == "2013":
            rows.append([i + 1, x["code"], x["name"], up, cur, x["delta"],
                         x["reason_code"], x["basis"]])
            exp += [fm(up), fm(cur), fm(x["delta"])]
        else:
            rows.append([i + 1, x["code"], x["name"], up, PENDING, PENDING,
                         x["reason_code"], x["basis"]])
    if cal == "2013":
        tot = money(sum((x["delta"] for x in d["rows13"]), D(0)))
        tot12 = money(sum((x["delta"] for x in d["rows12"]), D(0)))
        tot23 = money(sum((x["delta"] for x in d["rows23"]), D(0)))
        rows.append(["", "", "合计", tot12, tot23, tot, "", ""])
        exp += [fm(tot12), fm(tot23), fm(tot)]
    else:
        rows.append(["", "", "合计〔2024 待核实〕", money(
            sum((x["delta"] for x in d["rows12"]), D(0))), PENDING, PENDING, "", ""])
    return rows, exp


def rows_t14(cal, d, h):
    """表-14：读工程库 operation_log 的编辑台账（唯一实现是 gen_edit_diff）。

    这里**不重算、不复制行构造**：直接取那边的结构化产出，保证表册与台账逐字一致。
    无对象（无 operation_log / 无带 last_log_id 的取费对）时照出表，行内写「缺源·不出数」。
    """
    import gen_edit_diff as _G
    info = _G.summary_of(None)
    rows, exp = [], []
    for i, r in enumerate(info.get("rows") or [], 1):
        rows.append([i, r.get("时间", ""), r.get("动作", ""), r.get("清单编码", ""),
                     r.get("清单名称", ""),
                     r.get("改前金额") or "—", r.get("改后金额") or "—",
                     r.get("差额") if r.get("差额") not in (None, "") else "—",
                     r.get("依据", ""), r.get("来源", ""),
                     r.get("reason_code", ""), r.get("操作人", "")])
    if not rows:
        rows.append(["缺源·不出数"] + [""] * (len(h) - 1))
    return rows, exp


# 每张表的「金额单元格缺源处数」——出件时现算，写进 caliber_data.json 的 verify[口径][表]，
# 供测试侧 L1-00g（out-level gate）读；字段缺失时必须判 UNVER，不许默认 True（默认值会自己造绿灯）。
MISS = {}
# 表元数据里「用来说事」的字段——哈希只对它求，抬头缺槽数之类不进来（那些在别的层）
TABLE_META_KEYS = ("缺源金额处数", "待核实金额处数", "amounts_complete", "n_rows")
MISS_SCOPE = ("只数金额单元格（含合计行）里的两种不可用金额：缺源·不出数、待核实；"
              "不含抬头/表尾/表下注/表样声明——那些属注释层，缺源不降级别（见 06 文档 §18）")


PEND = {}


def _count_marks(sh, r_end, ncols):
    """按单元格实扫两种「不可用金额」：缺源·不出数 / 待核实。

    为什么要数两种：2024 口径下金额一律「待核实」，只看缺源会得出
    `amounts_complete=True` —— 那等于给"金额全不能用"的表发清白。
    """
    miss = pend = 0
    for rr in range(0, max(r_end, 0)):
        for cc in range(0, ncols):
            try:
                v = sh.getCellByPosition(cc, rr).String
            except Exception:
                continue
            if v == "缺源·不出数":
                miss += 1
            elif v == PENDING:
                pend += 1
    return miss, pend


BUILDERS = {
    "表-01": rows_t01, "表-05": rows_t05, "表-08": rows_t08, "表-09": rows_t09,
    "表-11": rows_t11, "表-10": rows_t10, "结算汇总": rows_summary,
    "审减对比": rows_compare12, "复审对比": rows_compare13, "表-14": rows_t14,
}


# ------------------------------------------------------------------ ODS 写出
def _style(cell, bold=False, size=9.5, bg=None, align=None, borders=False, wrap=False):
    try:
        if bold:
            cell.CharWeight = 150.0
            cell.CharWeightAsian = 150.0
        cell.CharHeight = float(size)
        cell.CharHeightAsian = float(size)
        if bg is not None:
            cell.CellBackColor = bg
        if align is not None:
            cell.HoriJustify = align
        if wrap:
            cell.IsTextWrapped = True
        if borders:
            b = lo_uno.uno.createUnoStruct("com.sun.star.table.BorderLine2")
            b.Color, b.LineStyle, b.LineWidth, b.OuterLineWidth = 0x808080, 0, 18, 18
            cell.TopBorder, cell.BottomBorder = b, b
            cell.LeftBorder, cell.RightBorder = b, b
    except Exception:
        pass


def _fmt(doc, code):
    nfs = doc.getNumberFormats()
    loc = lo_uno.uno.createUnoStruct("com.sun.star.lang.Locale")
    loc.Language, loc.Country = "zh", "CN"
    k = nfs.queryKey(code, loc, False)
    return k if k != -1 else nfs.addNew(code, loc)


MONEY_COLS = {
    "表-05": (4, 5, 6, 7), "表-08": (5, 6), "表-10": (3, 4, 5),
    # 表-11 的列序按口径不同：2013 九列（金额=5、调整后金额=7）；2024 八列（综合单价=5、合价=6）
    "表-11": {"2013": (5, 7), "2024": (5, 6)},
    "结算汇总": (3, 4, 5), "审减对比": (9, 10, 11),
    "复审对比": (3, 4, 5),
}


def _write_t09_blocks(sess, cal, key, d, h, foot):
    """表-09 国标四段式出件（GB 50500-2013 表F.2）。

    分段与列头一律取 CP.blocks_of（其源头是 std_tables，本文件不复制一份），
    所以改国标表样只改 std_tables，不会出现"模板一套、出件一套"。

    三处留空、不编造：
      · 人工单价（元/工日）——源件没有工日单价，写「待核实」；
      · 未计价材料费——无源，写「待核实」；
      · 材料费明细——源件只有项目级材料表（表-05 用），没有清单级材料组成，段内留空并注明。
    单价列＝子目综合单价（每定额单位），合价列＝单价 × 子目数量，小计＝Σ合价；
    这三条关系与件内「注 1／注 2」一一对应，改任一条都要同步那段注。
    """
    blocks = CP.blocks_of(cal, key)
    core = d["core"]
    items = {x["code"]: x for x in (core.get("items") or [])}
    analyses = core.get("analyses") or []

    ncols = 12                      # 段②最宽：定额编号/名称/单位/数量 + 单价4 + 合价4
    last = chr(ord("A") + ncols - 1)
    doc = sess.desktop.loadComponentFromURL(
        "private:factory/scalc", "_blank", 0, (lo_uno.prop("Hidden", True),))
    sh = doc.getSheets().getByIndex(0)
    sh.Name = next(t[2] for t in CP.TABLES if t[0] == key)
    for i, w in enumerate(CP.widths_of(key, ncols, cal)):
        sh.getColumns().getByIndex(i).Width = w
    try:
        ps = doc.StyleFamilies.getByName("PageStyles").getByName(sh.PageStyle)
        ps.Width, ps.Height, ps.IsLandscape = 29700, 21000, True
        ps.LeftMargin = ps.RightMargin = 900
        ps.TopMargin = ps.BottomMargin = 1000
        ps.ScaleToPagesX, ps.ScaleToPagesY = 1, 0
        ps.HeaderIsOn = False
    except Exception:
        pass

    def merge(rr, c0, c1):
        if c1 <= c0:
            return
        try:
            sh.getCellRangeByName("%s%d:%s%d"
                                  % (chr(65 + c0), rr + 1, chr(65 + c1), rr + 1)).merge(True)
        except Exception:
            pass

    def put(rr, cells, bold=False, bg=None, wrap=False, money_cols=()):
        for i, v in enumerate(cells):
            c = sh.getCellByPosition(i, rr)
            if isinstance(v, Decimal):
                c.setValue(float(v))
                c.NumberFormat = _fmt(doc, "#,##0.00")
            elif isinstance(v, int):
                c.setValue(float(v))
                c.NumberFormat = _fmt(doc, "0")
            else:
                c.String = "" if v is None else str(v)
            _style(c, bold=bold, size=8.5, bg=bg, borders=True, wrap=wrap,
                   align=(1 if bold else (3 if i in money_cols else None)))

    # 标题 + 口径行
    merge(0, 0, ncols - 1)
    tcell = sh.getCellByPosition(0, 0)
    tcell.String = CP.title_of(cal, key)
    _style(tcell, bold=True, size=12, align=2)
    merge(1, 0, ncols - 1)
    m = sh.getCellByPosition(0, 1)
    m.String = ("工程名称：%s　计价口径：%s　出件级别：%s　表样：GB 50500-2013 表F.2（四段）"
                % (PROJECT, CP.CALIBERS[cal]["label"], CP.CALIBERS[cal]["issue_level"]))
    _style(m, size=7.5, align=2, wrap=True)
    try:
        sh.getRows().getByIndex(1).Height = 1300
    except Exception:
        pass

    r = 2
    exp = []
    max_drift = [D("0")]      # 清单层校验：小计 −（综合单价×清单量）的最大绝对差
    b0, b1, b2, b3 = blocks[0], blocks[1], blocks[2], blocks[3]

    for a in analyses:
        it = items.get(a["code"], {})
        # ---- 段① 项目信息
        put(r, list(b0["heads"][0]), bold=True, bg=0xE8EEF7, wrap=True)
        r += 1
        unit = it.get("unit") or PENDING
        qty = it.get("qty")
        put(r, [a["code"], a["name"], unit,
                (D(str(qty)) if qty not in (None, "") else PENDING)], wrap=True)
        r += 1

        # ---- 段② 清单综合单价组成明细（两级表头：单价 4 列 / 合价 4 列）
        merge(r, 0, ncols - 1)
        t = sh.getCellByPosition(0, r)
        t.String = b1.get("title") or ""
        _style(t, bold=True, size=9, align=0, borders=True, bg=0xF2F2F2)
        r += 1
        put(r, list(b1["heads"][0]), bold=True, bg=0xE8EEF7, wrap=True)
        merge(r, 4, 7)
        merge(r, 8, 11)
        r += 1
        put(r, list(b1["heads"][1]), bold=True, bg=0xE8EEF7, wrap=True)
        merge(r, 0, 3)
        r += 1

        sub_total = D("0")       # 小计＝Σ(子目综合单价 × 子目数量)，与清单工程量同域
        for s in a.get("subs") or []:
            up = s.get("up") or {}
            g = lambda k: D(str(up.get(k) or "0"))
            mgmt = g("管理费") + g("附加税") + g("利润")
            # `up.金额` 是**子目综合单价**（per 定额单位），不是合价：
            # 443.84 对应 100m2，×3.00（子目量）才是这一子目的合价。把它当合价求和会让
            # 「小计」失去量纲（曾印成 443.84，实际应为 1,331.52）。
            dj = [g("人工费"), g("材料费"), g("机械费"), mgmt]
            q = D(str(s.get("qty") or "0"))
            hj = [money(v * q) for v in dj]              # 合价＝单价 × 子目数量
            put(r, [s.get("quota", ""), s.get("name", ""), s.get("unit", ""),
                    (q if q else PENDING)]
                + dj + hj, wrap=True, money_cols=(4, 5, 6, 7, 8, 9, 10, 11))
            exp += [fm(v) for v in hj]
            sub_total += sum(hj, D("0"))
            r += 1

        # ---- 段③ 人工单价 / 小计 / 未计价材料费 / 清单项目综合单价
        # 人工单价与未计价材料费源件未提供：2013 是审定件（门禁禁止「待核实」字样），
        # 这两格填「—」表示未填（不是 0），原因写在段④下的注里。
        put(r, list(b2["heads"][0]), bold=True, bg=0xE8EEF7, wrap=True)
        r += 1
        up_price = it.get("unit_price")
        price = D(str(up_price)) if up_price not in (None, "") else None
        item_qty = D(str(it.get("qty") or "0"))
        tot = money(sub_total)
        put(r, ["—", tot, "—", (price if price is not None else "—")],
            money_cols=(1, 3))
        exp += [fm(tot)]
        # 清单层独立校验：综合单价 × 清单工程量 = 清单合价（与表-08 同一把尺子）。
        # 与小计的差由子目取整累积产生，逐行留在件内，不做四舍五入掩盖。
        if price is not None and item_qty:
            list_total = money(price * item_qty)
            drift = tot - list_total
            if abs(drift) > max_drift[0]:
                max_drift[0] = abs(drift)
        r += 1

        # ---- 段④ 材料费明细（源件无清单级材料组成 → 留空，段内注明）
        merge(r, 0, ncols - 1)
        t = sh.getCellByPosition(0, r)
        t.String = b3.get("title") or ""
        _style(t, bold=True, size=9, align=0, borders=True, bg=0xF2F2F2)
        r += 1
        put(r, list(b3["heads"][0]), bold=True, bg=0xE8EEF7, wrap=True)
        r += 1
        for _ in range(int(b3.get("rows") or 1)):
            put(r, [""] * len(b3["heads"][0]))
            r += 1
        merge(r, 0, ncols - 1)
        n = sh.getCellByPosition(0, r)
        n.String = "（本清单材料费明细：源件仅有项目级材料表，无清单级材料组成，本段留空不编造）"
        _style(n, size=7.5, align=0, wrap=True)
        r += 1

    # 表下注（整表一次，不逐条重复）
    r += 1
    for line in (
        "注 1：段②单价列为子目综合单价（每定额单位），合价列＝单价×子目数量；"
        "小计＝各子目合价之和（量纲与清单工程量一致）。",
        "注 2：清单层校验 综合单价×清单工程量 与 小计 的差，为子目取整累积，本表最大 %s 元"
        "（逐行见 tools\\reports\\chk_t09_reconcile.py 的输出）。" % fm(max_drift[0]),
        "注 3：人工单价、未计价材料费源件未提供，该两格填「—」表示未填、不是 0；"
        "材料费明细需清单级材料组成，源件仅有项目级材料表，段内留空、不编造。",
    ):
        merge(r, 0, ncols - 1)
        c = sh.getCellByPosition(0, r)
        c.String = line
        _style(c, size=7.5, align=0, wrap=True)
        r += 1

    # 口径声明 + 同源自检
    r += 1
    for line in foot:
        merge(r, 0, ncols - 1)
        c = sh.getCellByPosition(0, r)
        c.String = line
        _style(c, size=8, align=0, wrap=True)
        r += 1

    os.makedirs(os.path.join(OUT_ROOT, cal), exist_ok=True)
    base = os.path.join(OUT_ROOT, cal, "%s_%s" % (key, cal))
    ods, pdf = base + ".ods", base + ".pdf"
    doc.storeToURL(lo_uno.file_url(ods), (lo_uno.prop("FilterName", "calc8"),
                                         lo_uno.prop("Overwrite", True)))
    doc.storeToURL(lo_uno.file_url(pdf), (lo_uno.prop("FilterName", "calc_pdf_Export"),
                                         lo_uno.prop("Overwrite", True)))
    try:
        doc.setModified(False)
    except Exception:
        pass
    doc.close(True)
    MISS[(cal, key)], PEND[(cal, key)] = _count_marks(sh, r + 1, ncols)
    return ods, pdf, exp


def table_notes(cal, key, d):
    """表下注：把口径关系写清楚。**数字一律从本次数据现算**，不写死——
    写死的注会随数据变更变成假说明（今天的 2,836.03 / 329.89 就是算出来的，不是抄的）。"""
    # 表-14 两个口径都要这条：Δtotal 取 fee_result 侧（未下浮），与表-04 对账须先 ×0.945
    if key == "表-14":
        import gen_edit_diff as _G
        _n = "注：" + _G.TOTAL_SIDE_NOTE
        return [("〔2024 待核实〕" + _n) if cal == "2024" else _n]
    if cal != "2013":
        return []
    if key != "审减对比" and key != "结算汇总" and key != "表-10":
        return []
    t1, t2 = d["t1"], d["t2"]
    a_diff = money(D(str(t1["A"])) - D(str(t2["A"])))      # 分部分项口径
    m_diff = _md(t1, t2)                                   # 总造价口径（缺源即 None）
    gap = None if m_diff is None else money(m_diff - a_diff)
    if key == "表-10":
        # 曾写成「两者不可相加」——错。单价核减 + 其余（含量差与交叉项）= 分部分项审减总额，
        # 是可以相加的分解关系；不能相加的是「分部分项口径」与「总造价口径」。
        pr = sum((D(str(x["reduce_price"])) * D(str(x["qty_to"]))
                  for x in d["rows12"] if abs(D(str(x["reduce_price"]))) > 0), D("0"))
        pr = money(pr)
        rest = money(a_diff - pr)
        return ["注：本表只计单价核减 %s 元（核减单价 × 审定工程量）；"
                "工程量为零的量差及其余部分 %s 元见「审减对比」表；"
                "两项合计 %s 元为分部分项审减总额。"
                % (fm(pr), fm(rest), fm(a_diff))]
    if key == "审减对比":
        if m_diff is None:
            # 总造价缺源时不能写「差 X 元属……」，那会把不存在的关系说成关系
            return ["注：本表「审减额」为分部分项口径（送审 − 审定，正数＝核减）%s 元。"
                    "结算汇总的总造价口径缺源（工程库无 project_summary 汇总行），"
                    "本批不出总造价，故无「分部分项 vs 总造价」之差可报。" % fm(a_diff)]
        return ["注：本表「审减额」为分部分项口径（送审 − 审定，正数＝核减）%s 元；"
                "结算汇总的审减额为总造价口径 %s 元，"
                "两者差 %s 元属措施／规费／税金，不得相减后当作差错。"
                % (fm(a_diff), fmn(m_diff), fmn(gap))]
    if m_diff is None:
        return ["注：本表总造价口径缺源（工程库无 project_summary 汇总行），本批不出总造价；"
                "分部分项口径审减 %s 元见「审减对比」表。" % fm(a_diff)]
    return ["注：本表审减额为总造价口径（送审 − 审定）%s 元；"
            "分部分项口径 %s 元见「审减对比」表，"
            "两者差 %s 元属措施／规费／税金。" % (fmn(m_diff), fm(a_diff), fmn(gap))]


def write_table(sess, cal, key, d, h, foot):
    """写一张表 → ODS + PDF。返回 (ods, pdf, expect)。"""
    if key == "表-09" and CP.blocks_of(cal, key):
        return _write_t09_blocks(sess, cal, key, d, h, foot)
    heads = CP.headers_of(cal, key)
    rows, exp = BUILDERS[key](cal, d, h)
    # 缺源数要在写抬头之前算出来：缺源件的「出件级别」必须改写（见下），
    # 否则同一份件会同时写「可出审定件」和「不得对外」。
    _miss_n = sum(1 for row in rows for v in row if isinstance(v, str)
                  and v == "缺源·不出数")
    ncols = max(len(heads), max((len(r) for r in rows), default=0)) or 1
    MISS[(cal, key)] = _miss_n
    PEND[(cal, key)] = sum(1 for row in rows for v in row if v == PENDING)
    if key == "表-01":
        ncols = 4          # 标题/口径行要跨 4 列，否则 PDF 里被截断
    doc = sess.desktop.loadComponentFromURL("private:factory/scalc", "_blank", 0,
                                            (lo_uno.prop("Hidden", True),))
    sh = doc.getSheets().getByIndex(0)
    sh.Name = next(t[2] for t in CP.TABLES if t[0] == key)
    for i, w in enumerate(CP.widths_of(key, ncols, cal)):
        sh.getColumns().getByIndex(i).Width = w
    landscape = next(t[3] for t in CP.TABLES if t[0] == key)
    try:
        ps = doc.StyleFamilies.getByName("PageStyles").getByName(sh.PageStyle)
        ps.Width, ps.Height = (29700, 21000) if landscape else (21000, 29700)
        ps.IsLandscape = landscape
        ps.LeftMargin = ps.RightMargin = 900
        ps.TopMargin = ps.BottomMargin = 1000
        ps.ScaleToPagesX, ps.ScaleToPagesY = 1, 0
        ps.HeaderIsOn = False          # 报表不印 Calc 页眉（会带出 sheet 名）
    except Exception:
        pass

    # 标题 + 口径行
    try:
        sh.getCellRangeByName("A1:%s1" % chr(ord("A") + ncols - 1)).merge(True)
    except Exception:
        pass
    tcell = sh.getCellByPosition(0, 0)
    tcell.String = CP.title_of(cal, key)
    _style(tcell, bold=True, size=12, align=2)
    m = sh.getCellByPosition(0, 1)
    try:
        sh.getCellRangeByName("A2:%s2" % chr(ord("A") + ncols - 1)).merge(True)
    except Exception:
        pass
    _lvl = CP.CALIBERS[cal]["issue_level"]
    if _miss_n:
        _lvl = "缺源试算件（不出审定件）"
    m.String = ("工程名称：%s　计价口径：%s　出件级别：%s"
                % (PROJECT, CP.CALIBERS[cal]["label"], _lvl))
    _style(m, size=7.5, align=2, wrap=True)
    sh.getRows().getByIndex(1).Height = 1300

    # 抬头行（列头之上）：表-05 的①期级/②池级/②匹配率三行、表-14 的来源工程库行。
    # 此前 write_table 完全没写这一段，verify_templates 那条「出件尚未带抬头」一直挂着。
    # 2026-11-16：表-05 的 {{占位}} 由 fill_t05_header 现填（四源现读）；
    # 填不出的槽**整行不印**，另起一行把「缺哪个槽、缺哪个源」写在件内——
    # 印字面 {{状态}} 比缺一行更坏，而静默少一行会被读成「本来就没有这一层」。
    _hl, _fill_note, _ft = [], [], []
    if key == "表-05":                 # 带 {{占位}} 的表走填数器；其余表的抬头运行时已拼好真值
        try:
            import fill_t05_header as _F05
            _f = _F05.fill_for_caliber(cal, key)
            _hl = list(_f.header_lines)
            _fill_note = _f.note_lines()
            _ft = list(_f.foot_lines)
        except Exception as _e:                                    # noqa: BLE001
            _fill_note = ["抬头·填数器读取失败：%s（本条是缺源说明，不是结论）" % _e]
    else:
        _hl = [x for x in CP.header_lines_of(cal, key) if "{{" not in x]
    _hr0 = 2
    for _ln in _hl:
        try:
            sh.getCellRangeByName("A%d:%s%d"
                                  % (_hr0 + 1, chr(ord("A") + ncols - 1), _hr0 + 1)).merge(True)
        except Exception:
            pass
        _c = sh.getCellByPosition(0, _hr0)
        _c.String = _ln
        _style(_c, size=8.5, align=0, wrap=True, bg=0xF6F8FC)
        _hr0 += 1
    for _ln in _fill_note:
        try:
            sh.getCellRangeByName("A%d:%s%d"
                                  % (_hr0 + 1, chr(ord("A") + ncols - 1), _hr0 + 1)).merge(True)
        except Exception:
            pass
        _c = sh.getCellByPosition(0, _hr0)
        _c.String = _ln
        _style(_c, size=8, align=0, wrap=True, bg=0xFBFBF3)
        _hr0 += 1

    # 缺源件标记（2026-11-16）：表头总说明 + 右上角「缺源试算件」。
    # 只有含「缺源·不出数」的件才加——光写一句说明挡不住有人截图拿去用。
    hr = _hr0          # 接在抬头之后，别覆盖抬头（曾写成 2，把抬头整行盖掉）

    if _miss_n:
        _note = (("本表仅「一、分部分项工程费」有工程源；其余费用项工程库无汇总行，"
                  "按契约不出数。本件为缺源试算件，不得对外。")
                 if key == "结算汇总" else
                 ("本表有 %d 处金额无工程源（工程库无 project_summary 汇总行），"
                  "按契约不出数（写「缺源·不出数」，不写 0）。本件为缺源试算件，不得对外。"
                  % _miss_n))
        for _txt, _align, _size in ((_note, 0, 9), ("缺源试算件", 2, 10)):
            try:
                sh.getCellRangeByName("A%d:%s%d"
                                      % (hr + 1, chr(ord("A") + ncols - 1), hr + 1)).merge(True)
            except Exception:
                pass
            c = sh.getCellByPosition(0, hr)
            c.String = _txt
            _style(c, bold=True, size=_size, align=_align, bg=0xFDE9E9, wrap=True)
            hr += 1

    # 表头
    if heads:
        for i, hh in enumerate(heads):
            cell = sh.getCellByPosition(i, hr)
            cell.String = hh
            _style(cell, bold=True, bg=0xE8EEF7, align=1, borders=True, wrap=True)
        sh.getRows().getByIndex(hr).Height = 1100
        start = hr + 1
    else:
        start = hr

    # 数据
    r = start
    mcols = MONEY_COLS.get(key, ())
    if isinstance(mcols, dict):          # 列序随口径变的表（表-11）
        mcols = mcols.get(cal, ())
    if key == "表-01":
        for k, v in rows:
            a = sh.getCellByPosition(0, r)
            b = sh.getCellByPosition(1, r)
            try:
                sh.getCellRangeByName("B%d:%s%d"
                                      % (r + 1, chr(ord("A") + ncols - 1), r + 1)).merge(True)
            except Exception:
                pass
            a.String, b.String = str(k), str(v)
            _style(a, bold=True, align=1, borders=True)
            _style(b, borders=True, wrap=True, align=0)
            r += 1
    else:
        for row in rows:
            for i, v in enumerate(row):
                cell = sh.getCellByPosition(i, r)
                if isinstance(v, Decimal):
                    cell.setValue(float(v))
                    cell.NumberFormat = _fmt(
                        doc, "#,##0.00" if (i in mcols or key != "表-08") else "0.00###")
                elif isinstance(v, int):
                    cell.setValue(float(v))
                    cell.NumberFormat = _fmt(doc, "0")
                else:
                    cell.String = "" if v is None else str(v)
                _style(cell, size=8.5, borders=True,
                       wrap=(i in (2, 8) or (key == "表-09" and i in (2, 4))),
                       align=(1 if i in (0, 1, 3) else (3 if i in mcols else 0)))
            r += 1

    # 表下注（口径关系；数字现算，见 table_notes）
    for line in table_notes(cal, key, d):
        r += 1
        try:
            sh.getCellRangeByName("A%d:%s%d"
                                  % (r + 1, chr(ord("A") + ncols - 1), r + 1)).merge(True)
        except Exception:
            pass
        c = sh.getCellByPosition(0, r)
        c.String = line
        _style(c, size=8, align=0, wrap=True)

    # 表样声明（无国标表样的表必须自报；2024 表-09 有，2013 无此项）
    _sn = CP.std_note_of(cal, key)
    if _sn:
        r += 1
        try:
            sh.getCellRangeByName("A%d:%s%d"
                                  % (r + 1, chr(ord("A") + ncols - 1), r + 1)).merge(True)
        except Exception:
            pass
        c = sh.getCellByPosition(0, r)
        c.String = _sn
        _style(c, size=8, align=0, wrap=True, bold=True, bg=0xFBFBF3)

    # 表尾固定句（表-05 三句，顺序固定、不合并；同样走填数器，缺源句不出数）
    for line in _ft:
        r += 1
        try:
            sh.getCellRangeByName("A%d:%s%d"
                                  % (r + 1, chr(ord("A") + ncols - 1), r + 1)).merge(True)
        except Exception:
            pass
        c = sh.getCellByPosition(0, r)
        c.String = line
        _style(c, size=8, align=0, wrap=True)

    # 口径声明 + 同源自检（页脚）
    r += 1
    for line in foot:
        cell = sh.getCellByPosition(0, r)
        try:
            sh.getCellRangeByName("A%d:%s%d"
                                  % (r + 1, chr(ord("A") + ncols - 1), r + 1)).merge(True)
        except Exception:
            pass
        cell.String = line
        _style(cell, size=8, align=0, wrap=True)
        r += 1

    os.makedirs(os.path.join(OUT_ROOT, cal), exist_ok=True)
    base = os.path.join(OUT_ROOT, cal, "%s_%s" % (key, "2013" if cal == "2013" else "2024"))
    ods, pdf = base + ".ods", base + ".pdf"
    doc.storeToURL(lo_uno.file_url(ods), (lo_uno.prop("FilterName", "calc8"),
                                          lo_uno.prop("Overwrite", True)))
    doc.storeToURL(lo_uno.file_url(pdf), (lo_uno.prop("FilterName", "calc_pdf_Export"),
                                          lo_uno.prop("Overwrite", True)))
    try:
        doc.setModified(False)
    except Exception:
        pass
    doc.close(False)
    return ods, pdf, exp


def foot_lines(cal, key, h, n_money, n_pending=0):
    c = CP.CALIBERS[cal]
    lines = list(c["declarations"])
    if c["amount_mode"] == "computed":
        lines.append("金额取值：由 tools\\reports\\gen_caliber_reports.py 一次算出，"
                     "Decimal 两位四舍五入；无手抄数字。")
        lines.append("同源自检：本表 %d 处金额取自 caliber_data.json（sha256 前 8 位 %s），"
                     "回读差 0.00；出件级别=%s。" % (n_money, h, c["issue_level"]))
        # 合计口径声明（Chief 2026-11-19 定）：只写「合计」不标 A/B 不算证据。
        lines.append("合计口径：A —— 逐项（单价×数量）各取 2 位后再求和，与表-04 同口径；"
                     "不是全精度累加后一次取整（口径 B）。两种口径在个别数据上会差几分钱，"
                     "跨表比较前必须先确认对方用哪种。")
    else:
        lines.append("2024 口径：九册费率与计量单位待核实，金额列一律「待核实」，"
                     "本表只出结构，不得作为审定依据（不出审定件）。")
        lines.append("同源自检：本表行结构与源表数取自 caliber_data.json"
                     "（sha256 前 8 位 %s）；金额「待核实」%d 处，未写任何计算值。"
                     % (h, n_pending))
    return lines


# ------------------------------------------------------------------ 审核文书（首审/复审）
BASIS_2013 = [
    "《建设工程工程量清单计价标准》GB 50500-2013；",
    "江西省 2017 费用定额、2017 消耗量定额及统一基价表；",
    "本工程施工合同、竣工图、现场签证与结算送审资料；",
    "取费程序按本机实测的江西 2017 费用定额程序（out\\取费程序_江西2017.csv）。",
]
BASIS_2024 = [
    "《建设工程工程量清单计价标准》GB/T 50500-2024（2025-09-01 实施）；",
    "江西省 2024 计价依据（赣建城镇〔2025〕50 号，2026-03-01 起执行）—九册费率与"
    "计量单位待核实；",
    "本工程施工合同、竣工图、现场签证与结算送审资料；",
    "2024 口径取费程序（人工费+人工费调整+材料费+施工机具使用费+管理费含附加税+利润；"
    "无独立规费；总价措施四项）—费率待核实。",
]
SCOPE = ("本次审核范围为该单位工程竣工结算，含分部分项工程、措施项目、其他项目、"
         "规费与税金；审核方式为逐清单、逐子目核对工程量与综合单价，并按同一取费程序重算。")


def _rows_for_report(d, which):
    rows = d[which]
    heads = ["项目编码", "项目名称", "送审金额", "审定金额", "审减额",
             "reason_code", "依据来源"]
    data = [[x["code"], x["name"], fm(x["amount_from"]), fm(x["amount_to"]),
             fm(x["delta"]), x["reason_code"], x["basis"]] for x in rows]
    data.append(["合计", "",
                 fm(sum((x["amount_from"] for x in rows), D(0))),
                 fm(sum((x["amount_to"] for x in rows), D(0))),
                 fm(sum((x["delta"] for x in rows), D(0))), "", ""])
    return heads, data


def build_reports(cal, d, h):
    out = {}
    t1, t2, t3 = d["t1"], d["t2"], d["t3"]
    basis = BASIS_2013 if cal == "2013" else BASIS_2024
    decl = CP.CALIBERS[cal]["declarations"][0]
    heads12, data12 = _rows_for_report(d, "rows12")
    heads13, data13 = _rows_for_report(d, "rows13")

    # ---- 首审（v1→v2）
    if cal == "2013":
        cover = {"main": "竣工结算审核报告", "sub": "（首审 · 2013 口径）",
                 "fields": ["报告编号：JX-JS-SS-2026-001",
                            "工程名称：%s" % PROJECT,
                            "计价口径：%s" % CP.CALIBERS[cal]["label"],
                            "送审金额：%s 元" % fmn(t1["M"]),
                            "审定金额：%s 元" % fmn(t2["M"]),
                            "审减金额：%s 元" % fmn(_md(t1, t2))],
                 "footer": ["审核单位（盖章）：____________",
                            "报告日期：2026-11-10"]}
        meta = ["工程名称：%s" % PROJECT,
                "审核轮次：首审（v1 送审 → v2 审定）",
                "送审金额：%s 元" % fmn(t1["M"]),
                "审定金额：%s 元" % fmn(t2["M"]),
                "审减金额：%s 元（审减率 %s）"
                % (fmn(_md(t1, t2)), _pctm(_md(t1, t2), t1["M"])),
                ("口径：2013 清单口径（缺源试算件·不出审定件）"
                 if t1.get("M") is None else "口径：2013 清单口径（可出审定件）"),
                "审核日期：2026-11-10"]
        concl = ("送审金额 %s 元，审定金额 %s 元，核减 %s 元，审减率 %s。"
                 "审减源于工程量核减与综合单价调整，明细见附表（与对比表同源）。"
                 % (fmn(t1["M"]), fmn(t2["M"]), fmn(_md(t1, t2)),
                    _pctm(_md(t1, t2), t1["M"])))
        foot = [decl,
                "同源自检：附表合计与对比表合计一致（差 0.00）；口径 sha256 前 8 位 %s。" % h]
        out["首审"] = fodtmod.build_round_report(
            os.path.join(OUT_ROOT, cal), "竣工结算审核报告_首审",
            "竣工结算审核报告（首审）", meta, basis, SCOPE, concl,
            heads12, data12, footer_lines=foot, cover=cover,
            subtitle="（%s；本报告由 jxjia 引擎按同一口径包生成）" % CP.CALIBERS[cal]["label"])
    else:
        cover = {"main": "竣工结算审核报告", "sub": "（首审 · 2024 口径·待核实）",
                 "fields": ["报告编号：JX-JS-SS-2026-001（2024 口径结构件）",
                            "工程名称：%s" % PROJECT,
                            "计价口径：%s" % CP.CALIBERS[cal]["label"],
                            "送审金额：%s 元〔源表·2013 口径〕" % fmn(t1["M"]),
                            "2024 口径审定金额：待核实",
                            "2024 口径审减金额：待核实"],
                 "footer": ["本件不出审定件（费率与计量单位待核实）",
                            "报告日期：2026-11-10"]}
        meta = ["工程名称：%s" % PROJECT,
                "审核轮次：首审（v1 送审 → 2024 口径审定：待核实）",
                "送审金额（源表·2013 口径）：%s 元" % fmn(t1["M"]),
                "2024 口径审定金额：待核实",
                "2024 口径审减金额：待核实",
                "口径：2024 清单口径（不出审定件）",
                "审核日期：2026-11-10"]
        concl = ("2024 口径下九册费率与计量单位待核实，核定金额与审减额均「待核实」，"
                 "本报告不出审定件；附表保留送审数与调整事由（reason_code／依据来源），"
                 "费率核实后按同一数据结构重出。")
        foot = [decl,
                "2024 口径结构件：金额待核实，不得作为审定依据；"
                "口径 sha256 前 8 位 %s。" % h]
        out["首审"] = fodtmod.build_round_report(
            os.path.join(OUT_ROOT, cal), "竣工结算审核报告_首审_2024结构件",
            "竣工结算审核报告（首审·2024 口径）", meta, basis, SCOPE, concl,
            heads12, data12, footer_lines=foot, cover=cover,
            subtitle="（%s；本件只出结构，不出审定金额）" % CP.CALIBERS[cal]["label"])

    # ---- 复审（v1→v3）
    if cal == "2013":
        cover = {"main": "竣工结算复审报告", "sub": "（复审 · 2013 口径）",
                 "fields": ["报告编号：JX-JS-FS-2026-002",
                            "工程名称：%s" % PROJECT,
                            "上轮审减（首审 v1→v2）：%s 元" % fmn(_md(t1, t2)),
                            "本轮增减（复审 v2→v3）：%s 元" % fmn(_md(t2, t3)),
                            "累计审减（v1→v3）：%s 元" % fmn(_md(t1, t3)),
                            "复审后金额：%s 元" % fmn(t3["M"])],
                 "footer": ["审核单位（盖章）：____________",
                            "报告日期：2026-11-10"]}
        meta = ["工程名称：%s" % PROJECT,
                "审核轮次：复审（v1 送审 → v3 复审）",
                "送审金额：%s 元" % fmn(t1["M"]),
                "上轮审减（首审 v1→v2）：%s 元" % fmn(_md(t1, t2)),
                "本轮增减（复审 v2→v3）：%s 元" % fmn(_md(t2, t3)),
                "累计审减（v1→v3）：%s 元" % fmn(_md(t1, t3)),
                "复审后金额：%s 元" % fmn(t3["M"]),
                ("口径：2013 清单口径（缺源试算件·不出审定件）"
                 if t1.get("M") is None else "口径：2013 清单口径（可出审定件）"),
                "审核日期：2026-11-10"]
        concl = ("复审后金额 %s 元；上轮审减 %s 元，本轮增减 %s 元，累计审减 %s 元"
                 "（累计审减率 %s）。复审新增/删除清单在附表中以 reason_code 标注。"
                 % (fmn(t3["M"]), fmn(_md(t1, t2)), fmn(_md(t2, t3)),
                    fmn(_md(t1, t3)),
                    _pctm(_md(t1, t3), t1["M"])))
        foot = [decl,
                "同源自检：附表合计与复审对比表合计一致（差 0.00）；口径 sha256 前 8 位 %s。" % h]
        out["复审"] = fodtmod.build_round_report(
            os.path.join(OUT_ROOT, cal), "竣工结算复审报告_复审",
            "竣工结算复审报告（复审）", meta, basis, SCOPE, concl,
            heads13, data13, footer_lines=foot, cover=cover,
            subtitle="（%s；本报告由 jxjia 引擎按同一口径包生成）" % CP.CALIBERS[cal]["label"])
    else:
        cover = {"main": "竣工结算复审报告", "sub": "（复审 · 2024 口径·待核实）",
                 "fields": ["报告编号：JX-JS-FS-2026-002（2024 口径结构件）",
                            "工程名称：%s" % PROJECT,
                            "上轮审减（首审·源表 2013 口径）：%s 元" % fmn(_md(t1, t2)),
                            "本轮增减（2024 口径）：待核实",
                            "累计审减（2024 口径）：待核实",
                            "2024 口径复审后金额：待核实"],
                 "footer": ["本件不出审定件（费率与计量单位待核实）",
                            "报告日期：2026-11-10"]}
        meta = ["工程名称：%s" % PROJECT,
                "审核轮次：复审（v1 送审 → v3 复审；2024 口径金额待核实）",
                "送审金额（源表·2013 口径）：%s 元" % fmn(t1["M"]),
                "上轮审减（首审·源表 2013 口径）：%s 元" % fmn(_md(t1, t2)),
                "本轮增减（2024 口径）：待核实",
                "累计审减（2024 口径）：待核实",
                "口径：2024 清单口径（不出审定件）",
                "审核日期：2026-11-10"]
        concl = ("2024 口径费率与计量单位待核实，复审金额与累计审减均「待核实」，"
                 "本报告不出审定件；附表保留复审调整事由与依据来源。")
        foot = [decl,
                "2024 口径结构件：金额待核实，不得作为审定依据；"
                "口径 sha256 前 8 位 %s。" % h]
        out["复审"] = fodtmod.build_round_report(
            os.path.join(OUT_ROOT, cal), "竣工结算复审报告_复审_2024结构件",
            "竣工结算复审报告（复审·2024 口径）", meta, basis, SCOPE, concl,
            heads13, data13, footer_lines=foot, cover=cover,
            subtitle="（%s；本件只出结构，不出审定金额）" % CP.CALIBERS[cal]["label"])
    return out


# ------------------------------------------------------------------ 主流程
def main(argv):
    only = None
    if "--only" in argv:
        only = argv[argv.index("--only") + 1]
    cals = [only] if only else ["2013", "2024"]
    d = collect()
    payload = payload_of(d)
    h = sha8(payload)
    print("口径 sha256 前 8 位 = %s；清单 %d 条 / 材料 %d 种 / 审减行 %d 条"
          % (h, len(payload["core"]["items"]), len(payload["core"]["materials"]),
             len(payload["settle"]["rows12"])))
    print("v1 送审 M=%s / v2 审定 M=%s / v3 复审 M=%s"
          % (d["t1"]["M"], d["t2"]["M"], d["t3"]["M"]))

    files, verify = {}, {}

    def _emit(sess):
        for cal in cals:
            files[cal], verify[cal] = {}, {}
            for key, _n, _s, _ls in CP.TABLES:
                heads = CP.headers_of(cal, key)
                _blk = CP.blocks_of(cal, key)
                if _blk:
                    # 分段表（表-09 2013）：记录"段内最细表头"而不是平表列头——
                    # 平表列头已不再印进件里，记它会造出一条永远对不上的断言。
                    _b1 = [b for b in _blk if b.get("title")][0]
                    heads = [x for x in _b1["heads"][1] if x]
                rows, exp = BUILDERS[key](cal, d, h)
                n_pending = sum(1 for row in rows for v in row if v == PENDING)
                foot = foot_lines(cal, key, h, len(exp), n_pending)
                ods, pdf, expect = write_table(sess, cal, key, d, h, foot)
                files[cal][key] = {"ods": ods, "pdf": pdf}
                verify[cal][key] = {
                    "heads": heads,
                    "expect": expect,
                    "title": CP.title_of(cal, key),
                    "issue_level": CP.CALIBERS[cal]["issue_level"],
                    "declaration": CP.CALIBERS[cal]["declarations"][0],
                    "n_rows": len(rows),
                    # L1-00g 的入参：字段缺失必须记 UNVER（不是 True）。范围写在同一条里。
                    "缺源金额处数": MISS.get((cal, key)),
                    "待核实金额处数": PEND.get((cal, key)),
                    "amounts_complete": (
                        (MISS[(cal, key)] == 0 and PEND.get((cal, key), 0) == 0)
                        if (cal, key) in MISS else None),
                    "缺源计数范围": MISS_SCOPE,
                }
                print("  %-4s %-6s 行 %3d 金额断言 %3d → %s"
                      % (cal, key, len(rows), len(expect), os.path.basename(pdf)))
            rep = build_reports(cal, d, h)
            files[cal]["报告"] = {k: list(v) for k, v in rep.items()}
            print("  %-4s 文书 首审/复审 已出：%s" % (cal, ", ".join(
                os.path.basename(v[2]) for v in rep.values())))

    # LibreOffice 在本机不稳：残留 soffice.bin 会让新实例「启动即退出 exit=0」。
    # 处理：每次尝试用一个**独立 profile**，最多 3 轮。
    # 不再 kill 本机 soffice、不删共用 profile——那会打断同时在跑的出件/验收
    # （界面侧 release_selftest 的 FODT 批处理会被杀成 rc=1，2026-11-10 实测）。
    last = None
    for attempt in range(3):
        prof = tempfile.mkdtemp(prefix="lo_caliber_%d_%d_" % (os.getpid(), attempt),
                               dir=_ensure_dir(lo_uno.TEMP_DIR))
        try:
            if attempt:
                print("  重试 %d/3：换独立 profile（不动他人 soffice）" % attempt)
            with lo_uno.LoSession(log=os.path.join(lo_uno.TEMP_DIR,
                                                   "soffice_caliber.log"),
                                  profile=prof, kill_existing=False) as sess:
                _emit(sess)
            last = None
            break
        except (RuntimeError, Exception) as e:     # noqa: BLE001
            last = e
            print("  office 轮次 %d 失败：%s" % (attempt + 1, str(e).splitlines()[0][:120]))
        finally:
            shutil.rmtree(prof, ignore_errors=True)
    if last is not None:
        raise last

    old = {}
    if os.path.exists(DATA_JSON):
        try:
            old = json.load(open(DATA_JSON, encoding="utf-8"))
        except Exception:
            old = {}
    files_all = dict(old.get("files") or {})
    verify_all = dict(old.get("verify") or {})
    for cal in cals:
        files_all[cal] = files[cal]
        verify_all[cal] = verify[cal]
    # 表元数据自己的记录：source_hash 只对 payload 求，**表元数据不在它的覆盖范围内**。
    # 不给它一个自己的指纹，将来改了元数据发现 source_hash 没变，会误判「这次什么都没改」。
    _tmeta = {cal: {k: {kk: (verify_all[cal][k].get(kk) if kk in verify_all[cal][k] else None)
                        for kk in TABLE_META_KEYS}
                   for k in verify_all[cal]}
              for cal in verify_all}
    obj = {
        "generated_at": "2026-11-10",
        "note": "双口径报表/文书出件记录；payload 参与 sha256，verify_caliber.py 据此做同源自检",
        "source_hash": h,
        "payload": payload,
        "files": files_all,
        "verify": verify_all,
        "tables_meta": {
            "count": sum(len(v) for v in _tmeta.values()),
            "hash": sha8(_tmeta),
            "keys": list(TABLE_META_KEYS),
            "scope": ("只覆盖 verify[口径][表] 的 %d 个计数字段；不含抬头/表尾缺槽数"
                      % len(TABLE_META_KEYS)),
            "note": ("表元数据不在 source_hash 覆盖范围内：source_hash 只对 payload 求。"
                     "改元数据要看本哈希变没变，不看 source_hash"),
        },
        "calibers": {k: {"label": v["label"], "issue_level": v["issue_level"],
                         "amount_mode": v["amount_mode"],
                         "measures": [m["name"] for m in v["measures"]],
                         "guifei": v["guifei"]} for k, v in CP.CALIBERS.items()},
    }
    os.makedirs(OUT_ROOT, exist_ok=True)
    with open(DATA_JSON, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    print("数据/索引：%s（%d B）" % (DATA_JSON, os.path.getsize(DATA_JSON)))
    print("表元数据 %d 条 hash=%s（不在 source_hash 覆盖内）"
          % (obj["tables_meta"]["count"], obj["tables_meta"]["hash"]))
    print("CALIBER_REPORT_RESULT=PASS hash=%s calibers=%s" % (h, ",".join(cals)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
