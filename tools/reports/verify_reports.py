# -*- coding: utf-8 -*-
"""P4 报表回读校验（门禁）：P4.1 五张核心 + P4.2 结算审核（首审/复审共 5 份）。

逐份抽 PDF 文本核关键数并渲染首页 PNG；任一处缺失即 FAIL。
"""

import os

import pymupdf

OUT = r"D:\dsh\计价软件\out\reports"
PREV = os.path.join(OUT, "preview")
os.makedirs(PREV, exist_ok=True)

CHECKS = [
    # P4.1 五张核心报表
    ("表-01_总说明.pdf", ["总  说  明", "某单层门房", "2017 费用定额", "一般计税"]),
    ("表-05_主要材料及价差.pdf", ["主要材料及价差", "钢筋", "SBS卷材", "价差合计"]),
    ("表-08_分部分项与单价措施.pdf", ["分部分项工程和单价措施", "010402001001",
                                "缺源·不出数", "合计"]),
    ("表-09_综合单价分析.pdf", ["综合单价分析", "DE04", "现浇构造柱", "附加税"]),
    ("表-11_总价措施.pdf", ["总价措施", "安全文明环保费", "9.43", "缺源·不出数"]),
    # P4.2 首审（v1→v2）
    ("settle/表-10_综合单价调整表.pdf",
     ["综合单价调整表", "5,483.59", "5,200.00", "PRICE_REDUCE", "依据来源"]),
    ("settle/送审审定审减对比表.pdf",
     ["审减对比", "缺源·不出数", "reason_code", "QTY_REDUCE", "核减量"]),
    ("settle/竣工结算审核报告.pdf",
     ["竣工结算审核报告", "首审", "审核依据", "审核结论", "审减明细", "签字页",
      "缺源·不出数"]),
    # P4.2 复审（v1→v3）
    ("settle/复审对比表.pdf",
     ["复审", "上轮审减", "本轮增减", "累计审减", "缺源·不出数",
      "DELETE"]),
    ("settle/竣工结算复审报告.pdf",
     ["竣工结算复审报告", "复审", "上轮审减（首审", "累计审减", "缺源·不出数",
      "签字页"]),
]


def main():
    bad = 0
    for rel, needles in CHECKS:
        path = os.path.join(OUT, rel)
        if not os.path.exists(path):
            print("MISSING %s" % rel)
            bad += 1
            continue
        doc = pymupdf.open(path)
        text = "".join(p.get_text() for p in doc)
        miss = [n for n in needles if n not in text]
        print("%-38s pages=%d size=%7d 缺失=%s"
              % (rel, doc.page_count, os.path.getsize(path), miss or "无"))
        if miss:
            bad += 1
        png = os.path.join(PREV, rel.replace("/", "__").replace(".pdf", ".png"))
        doc[0].get_pixmap(dpi=90).save(png)
        doc.close()
    print("P4_VERIFY_RESULT=%s bad=%d 共 %d 份" % ("PASS" if bad == 0 else "FAIL", bad,
                                                len(CHECKS)))
    print("效力：自洽性检查（P4 十份报表 vs 同源数据）——不证明与源件一致。")
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
