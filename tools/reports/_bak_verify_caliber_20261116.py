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
                ent["issue_level"] in ptext.replace("\n", ""), "")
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
            for key, needle in (("结算汇总", fm(t2["M"])), ("审减对比", "2,836.03"),
                                ("表-11", fm(core["measures_total"])),
                                ("表-08", fm(money(core["A"]) + money(core["B"])))):
                p = obj["files"][cal][key]["pdf"]
                t = pdf_text(p)[0]
                chk("2024 %-5s 未出现 2013 口径金额 %s" % (key, needle),
                    needle not in t, "出现了 2013 金额 %s" % needle)

    # ---------------- ④ 复算（只依赖 payload，不读表） ----------------
    a_sum = money(sum(D(i["amount"]) for i in core["items"]))
    chk("复算：表-08 Σ清单合价 = payload A",
        a_sum == money(core["A"]), "%s vs %s" % (a_sum, core["A"]))
    m_sum = money(sum(D(m["amount"]) for m in core["measures"]))
    chk("复算：表-11 Σ措施金额 = 措施合计",
        m_sum == money(core["measures_total"]), "%s vs %s"
        % (m_sum, core["measures_total"]))
    d12 = money(sum(D(r["delta"]) for r in st["rows12"]))
    chk("复算：审减对比 Σ审减 = 分部分项审减（审定−送审）",
        d12 == money(money(t2["A"]) - money(t1["A"])),
        "%s vs %s" % (d12, money(money(t2["A"]) - money(t1["A"]))))
    chk("复算：结算汇总 送审−审定 = 首审审减 2,836.03",
        money(money(t1["M"]) - money(t2["M"])) == D("2836.03"),
        str(money(money(t1["M"]) - money(t2["M"]))))
    chk("复算：复审累计审减 = 6,706.18",
        money(money(t1["M"]) - money(t3["M"])) == D("6706.18"),
        str(money(money(t1["M"]) - money(t3["M"]))))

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
                needles = (["2,836.03"] if which == "首审" else ["6,706.18", "2,836.03"])
                chk("%s %s 金额同源命中 %s" % (cal, which, needles),
                    all(n in c for n in needles), "")
                chk("%s %s 声明可出审定件" % (cal, which),
                    "2013 清单口径（可出审定件）" in c, "")
            else:
                chk("%s %s 写「待核实·不出审定件」" % (cal, which),
                    "待核实" in c and "不出审定件" in c, "")
                chk("%s %s 不写核定额" % (cal, which),
                    fm(t2["M"]) not in c, "出现 2013 审定总额")

    print("CALIBER_VERIFY_RESULT=%s pass=%d fail=%d na=%d"
          % ("PASS" if not BAD else "FAIL", len(OK), len(BAD), len(NA)))
    return 0 if not BAD else 1


if __name__ == "__main__":
    sys.exit(main())
