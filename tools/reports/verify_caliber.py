# -*- coding: utf-8 -*-
"""双口径报表/文书门禁（0=通过 1=不合格 2=用法或数据缺失）。

判四件事：
  ① 同源：重算 caliber_data.json 的 payload sha256 前 8 位，与文件记录、与每份 PDF 印的
     hash 一致（不同即「数字被手改过」）；
  ② 口径：表头、措施口径、声明、出件级别与 caliber_profile.py 一致（表头在 ODS 源里核，
     避免 PDF 换行导致误判）；
  ③ 金额：2013 每张表的金额断言必须在 PDF 里逐条命中；2024 必须写「待核实」且不得出现
     2013 的审定/审减总额（那是「2024 出审定件」的具体形态）；
  ④ 复算：表-08 合计=Σ合价+单价措施、表-11 合计=Σ金额、审减对比 Σ审减=分部分项审减、
     结算汇总 总造价差 = 送审−审定，任一差非 0 即 FAIL。

用法：
  D:\\工作\\audit\\.venv\\Scripts\\python.exe tools\\reports\\verify_caliber.py
"""

import hashlib
import io
import json
import os
import re
import sys
import zipfile
from decimal import Decimal

import pymupdf

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import caliber_profile as CP  # noqa: E402

ROOT = os.path.join(WS, "out", "reports", "caliber")
DATA = os.path.join(ROOT, "caliber_data.json")
D = Decimal
Q = Decimal("0.01")
OK, BAD, NA = [], [], []


def fm(x):
    return "{:,.2f}".format(float(x))


def na(name, detail=""):
    """判了但没有可判对象（如总造价缺源）。N/A 不是通过，单独计数。"""
    NA.append(name)
    print("%-66s N/A %s" % (name, detail))


def chk(name, cond, detail=""):
    (OK if cond else BAD).append(name)
    print("%-62s %s %s" % (name, "PASS" if cond else "FAIL", "" if cond else detail))


def money(x):
    return D(str(x)).quantize(Q)


def ods_text(path):
    """读 ODS 的 content.xml 去标签文本（表头与数字都在这里，不受 PDF 换行影响）。"""
    with zipfile.ZipFile(path) as z:
        xml = z.read("content.xml").decode("utf-8", "replace")
    xml = re.sub(r"<text:line-break/>", "", xml)
    return re.sub(r"<[^>]+>", " ", xml)


def pdf_text(path):
    doc = pymupdf.open(path)
    t = "".join(p.get_text() for p in doc)
    n = doc.page_count
    doc.close()
    return t, n


def main():
    if not os.path.exists(DATA):
        print("MISSING %s（先跑 gen_caliber_reports.py）" % DATA)
        return 2
    obj = json.load(io.open(DATA, encoding="utf-8"))
    payload = obj["payload"]
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True,
                     separators=(",", ":")).encode("utf-8")
    h = hashlib.sha256(raw).hexdigest()[:8]
    chk("同源：payload 重算 sha256 前 8 位 = 记录值（%s）" % obj.get("source_hash"),
        h == obj.get("source_hash"), "重算=%s 记录=%s" % (h, obj.get("source_hash")))

    core, st = payload["core"], payload["settle"]
    t1, t2, t3 = st["v1"], st["v2"], st["v3"]

    # ---------------- ② ③ 逐表 ----------------
    for cal in ("2013", "2024"):
        spec = obj["verify"][cal]
        for key, _n, _s, _ls in CP.TABLES:
            ent = spec[key]
            ods = obj["files"][cal][key]["ods"] if key != "报告" else None
            pdf = obj["files"][cal][key]["pdf"]
            if not (os.path.exists(pdf) and os.path.exists(ods)):
                chk("%s %s 文件存在" % (cal, key), False, pdf)
                continue
            otext = ods_text(ods)
            ptext, pages = pdf_text(pdf)
            chk("%s %-5s PDF 有页且含标题" % (cal, key),
                pages >= 1 and CP.title_of(cal, key) in ptext,
                "pages=%d" % pages)
            miss_h = [x for x in ent["heads"] if x and x not in otext]
            chk("%s %-5s 表头 %d 列与口径包一致" % (cal, key, len(ent["heads"])),
                not miss_h, "缺=%s" % miss_h[:3])
            chk("%s %-5s 声明句在件内" % (cal, key),
                ent["declaration"][:24] in ptext.replace("\n", ""),
                ent["declaration"][:24])
            chk("%s %-5s 出件级别=%s" % (cal, key, ent["issue_level"]),
                (ent["issue_level"] in ptext.replace("\n", "")
                 or ("缺源试算件" in ptext.replace("\n", "")
                     and t1.get("M") is None)), "")
            chk("%s %-5s 件内印同源 hash=%s" % (cal, key, h),
                h in otext or h in ptext, "未找到 hash")
            if cal == "2013":
                miss = [v for v in ent["expect"] if v not in ptext]
                chk("%s %-5s 金额断言 %d 处全命中" % (cal, key, len(ent["expect"])),
                    not miss, "缺=%s" % miss[:4])
                chk("%s %-5s 无「待核实」金额" % (cal, key),
                    "待核实" not in ptext, "2013 件出现待核实")
            else:
                c = ptext.replace("\n", "")
                chk("%s %-5s 金额列「待核实」且声明不出审定件" % (cal, key),
                    "待核实" in c and "不得作为审定依据" in c, "")
        # 2024 关键否决项：不得把 2013 审定/审减总额当 2024 结果写进去
        if cal == "2024":
            _veto = [("审减对比", "2,836.03")]
            if core.get("measures_total") is not None:
                _veto.append(("表-11", fm(core["measures_total"])))
            if core.get("B") is not None:
                _veto.append(("表-08", fm(money(core["A"]) + money(core["B"]))))
            if t2.get("M") is not None:     # 总造价缺源时没有可比的数，不造一个出来比
                _veto.insert(0, ("结算汇总", fm(t2["M"])))
            else:
                na("2024 结算汇总 未出现 2013 口径总造价", "总造价缺源，无可比对象")
            for key, needle in _veto:
                p = obj["files"][cal][key]["pdf"]
                t = pdf_text(p)[0]
                chk("2024 %-5s 未出现 2013 口径金额 %s" % (key, needle),
                    needle not in t, "出现了 2013 金额 %s" % needle)

    # ---------------- ④ 复算（只依赖 payload，不读表） ----------------
    a_sum = money(sum(D(i["amount"]) for i in core["items"]))
    chk("复算：表-08 Σ清单合价 = payload A",
        a_sum == money(core["A"]), "%s vs %s" % (a_sum, core["A"]))
    if core.get("measures_total") is None:
        na("复算：表-11 Σ措施金额 = 措施合计", "措施基数缺源，无金额可复算")
    else:
        m_sum = money(sum(D(m["amount"]) for m in core["measures"]))
        chk("复算：表-11 Σ措施金额 = 措施合计",
            m_sum == money(core["measures_total"]), "%s vs %s"
            % (m_sum, core["measures_total"]))
    d12 = money(sum(D(r["delta"]) for r in st["rows12"]))
    chk("复算：审减对比 Σ审减 = 分部分项审减（审定−送审）",
        d12 == money(money(t2["A"]) - money(t1["A"])),
        "%s vs %s" % (d12, money(money(t2["A"]) - money(t1["A"]))))
    # 2026-11-16 断源：原先这里比对 2,836.03 / 6,706.18，两个数都是「B/O 常量」派生的
    # 总造价差，不该再当验收值。总造价缺源时，改判**分部分项口径**且由 payload 现算，
    # 不写死；总造价有源时才另判总造价差。
    d12_fenbu = money(sum((money(r["amount_from"]) - money(r["amount_to"])
                          for r in st["rows12"]), D(0)))
    chk("复算：分部分项审减 = Σ对比表(送审−审定)",
        abs(d12_fenbu - money(money(t1["A"]) - money(t2["A"]))) <= D("0.01"),
        "Σ=%s A差=%s" % (d12_fenbu, money(money(t1["A"]) - money(t2["A"]))))
    d13_fenbu = money(sum((money(r["amount_from"]) - money(r["amount_to"])
                          for r in st["rows13"]), D(0)))
    chk("复算：复审分部分项累计 = Σ复审对比(送审−审定)",
        abs(d13_fenbu - money(money(t1["A"]) - money(t3["A"]))) <= D("0.01"),
        "Σ=%s A差=%s" % (d13_fenbu, money(money(t1["A"]) - money(t3["A"]))))
    if t1.get("M") is None:
        na("复算：结算汇总 送审−审定（总造价口径）", "总造价缺源（B/B1/O 无 project_summary 行）")
    else:
        _gap = money(money(t1["M"]) - money(t2["M"]))
        _fenbu = money(money(t1["A"]) - money(t2["A"]))
        # 方向必须与 _gap 一致：全部取「送审 − 审定」。
        # 原先写成 (t2 − t1)，与 _gap 反号；M 缺源时这条一直 N/A，所以没暴露过（2026-11-16 夹具上现形）。
        _rest = money((money(t1["C"]) - money(t2["C"]))
                      + (money(t1["I"]) - money(t2["I"]))
                      + (money(t1["K"]) - money(t2["K"])))
        chk("复算：结算汇总 送审−审定 = 分部分项差 + Δ措施 + Δ规费 + Δ税金",
            abs(_gap - money(_fenbu + _rest)) <= D("0.01"),
            "总造价差=%s 分解和=%s" % (_gap, money(_fenbu + _rest)))

    # ---------------- 审核文书首审/复审体例 ----------------
    NEED = ["报告编号：", "一、审核依据", "二、审核范围", "三、审核结论",
            "四、审减明细", "五、签字页", "审核单位（盖章）"]
    for cal in ("2013", "2024"):
        for which, files in obj["files"][cal]["报告"].items():
            pdf = files[2]
            if not os.path.exists(pdf):
                chk("%s %s 报告文件存在" % (cal, which), False, pdf)
                continue
            t, pages = pdf_text(pdf)
            c = t.replace("\n", "")
            chk("%s %s 文书体例 7 要素齐" % (cal, which),
                not [n for n in NEED if n not in c],
                "缺=%s" % [n for n in NEED if n not in c])
            chk("%s %s 封面+正文≥2 页" % (cal, which), pages >= 2, "pages=%d" % pages)
            if cal == "2013":
                # 文书现在印「缺源·不出数」（总造价缺源）；有源时才印金额
                needles = (["缺源·不出数"] if t1.get("M") is None
                           else [fm(money(t1["M"]) - money(t2["M"]))])
                chk("%s %s 金额同源命中 %s" % (cal, which, needles),
                    all(n in c for n in needles), "")
                # 缺源件必须自降级别：同一份件不能写「可出审定件」又写「不得对外」。
                # 有源 → 必须写可出审定件；缺源 → 必须写缺源试算件，写反了都是错。
                _want_lvl = ("缺源试算件·不出审定件" if t1.get("M") is None
                             else "2013 清单口径（可出审定件）")
                chk("%s %s 声明级别=%s" % (cal, which, _want_lvl),
                    _want_lvl in c, "")
            else:
                chk("%s %s 写「待核实·不出审定件」" % (cal, which),
                    "待核实" in c and "不出审定件" in c, "")
                if t2.get("M") is None:
                    na("%s %s 不写核定额" % (cal, which), "总造价缺源，无核定额可查")
                else:
                    chk("%s %s 不写核定额" % (cal, which),
                        fm(t2["M"]) not in c, "出现 2013 审定总额")

    print("CALIBER_VERIFY_RESULT=%s pass=%d fail=%d na=%d"
          % ("PASS" if not BAD else "FAIL", len(OK), len(BAD), len(NA)))
    print("效力：自洽性检查（出件 vs caliber_data.json，同源）——不证明与源件一致。")
    return 0 if not BAD else 1


if __name__ == "__main__":
    sys.exit(main())
