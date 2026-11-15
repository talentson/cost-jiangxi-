# -*- coding: utf-8 -*-
"""信息价「期次登记」——引擎侧唯一事实源（2026-11-11 Chief 交办）。

为什么单独做期次：Chief 定的口径是「**工程同期**省信息价，不得用别的期次顶」。
要判「同期」就必须先有一张可核对的期次表：期号 → 发布日 → 原件路径。
本脚本只登记**期次与原件**（可复核事实），不抽取价格数值——数值归数据侧 `info_price` 库。

源目录
------
- 省材料信息价：`D:\\文档\\个人知识库\\sources\\江西造价信息\\files\\各期常用材料价格参考信息`
  目录名形如 `2021-06-30_江西省材料价格参考信息2021年第6期` → 期号 `2021年第6期`、期间 `2021-06`；
- 设区市人工机械季价：`...\\files\\江西省各设区市建筑人工机械设备信息参考价`
  文件名形如 `江西省各设区市2026年第一季度建筑人工机械设备信息参考价(…).pdf` → 期间 `2026Q1`。
  少量文件名为随机串（如 `be734TQT.pdf`），无从判定期次 → 记 `未识别`，**不猜**。

产出
----
`out\\info_price\\期次登记.json` / `.csv`：
  kind / period / period_label / publish_date / dir / files / identifiable

复现：
  python tools\\engine\\price_period.py            # 登记 + 打印覆盖区间
  python tools\\engine\\price_period.py --check 2021-06
"""
import argparse
import csv
import json
import os
import re
import sys

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC_ROOT = os.environ.get(
    "JXJIA_INFO_PRICE_SRC",
    r"D:\文档\个人知识库\sources\江西造价信息\files")
OUT_DIR = os.path.join(WS, "out", "info_price")

KIND_MATERIAL = "省材料信息价"
KIND_LABOR = "设区市人工机械季价"

CN_NUM = {"一": 1, "二": 2, "三": 3, "四": 4}
RE_MAT_DIR = re.compile(r"^(\d{4})-(\d{2})-(\d{2})_(.+)$")
RE_MAT_LABEL = re.compile(r"材料价格参考信息\s*(\d{4})\s*年第\s*(\d{1,2})\s*期")
RE_LABOR = re.compile(r"(\d{4})\s*年第\s*([一二三四])\s*季度")


def _files(d):
    out = []
    for r, _ds, fs in os.walk(d):
        for f in fs:
            out.append(os.path.join(r, f))
    return sorted(out)


def scan_material(root):
    """省材料信息价：按目录名登记，期号以目录名为准（原件名可能重复带 .pdf.pdf）。"""
    base = os.path.join(root, "各期常用材料价格参考信息")
    rows = []
    if not os.path.isdir(base):
        return rows
    for name in sorted(os.listdir(base)):
        p = os.path.join(base, name)
        if not os.path.isdir(p):
            continue
        m = RE_MAT_DIR.match(name)
        if not m:
            rows.append({"kind": KIND_MATERIAL, "period": None, "period_label": None,
                         "publish_date": None, "dir": p, "files": _files(p),
                         "identifiable": False, "note": "目录名不符合 YYYY-MM-DD_描述"})
            continue
        y, mo, dd, desc = m.group(1), m.group(2), m.group(3), m.group(4)
        lm = RE_MAT_LABEL.search(desc)
        if lm:
            label = "江西省材料价格参考信息%s年第%d期" % (lm.group(1), int(lm.group(2)))
            issue = "%s年第%d期" % (lm.group(1), int(lm.group(2)))
            # 期间以**期号**为准，不以发布日为准：如 2024-01-04 发布的「2023年第12期」属 2023-12
            period = "%s-%02d" % (lm.group(1), int(lm.group(2)))
        else:
            label, issue = desc, desc
            period = "%s-%s" % (y, mo)
        rows.append({"kind": KIND_MATERIAL, "period": period,
                     "period_label": label, "issue": issue, "is_issue": bool(lm),
                     "publish_date": "%s-%s-%s" % (y, mo, dd),
                     "dir": p, "files": _files(p), "identifiable": True})
    return rows


def scan_labor(root):
    """设区市人工机械季价：按期从文件名登记；随机文件名单列未识别。"""
    base = os.path.join(root, "江西省各设区市建筑人工机械设备信息参考价")
    rows = []
    if not os.path.isdir(base):
        return rows
    for fp in _files(base):
        fn = os.path.basename(fp)
        if fn.endswith((".ocr.jsonl", ".ocr.txt")):
            continue
        m = RE_LABOR.search(fn)
        if not m:
            rows.append({"kind": KIND_LABOR, "period": None, "period_label": None,
                         "publish_date": None, "dir": base, "files": [fp],
                         "identifiable": False, "note": "文件名无年月季，待人工登记"})
            continue
        y, q = m.group(1), CN_NUM[m.group(2)]
        rows.append({"kind": KIND_LABOR, "period": "%sQ%d" % (y, q),
                     "period_label": "江西省各设区市%s年第%s季度建筑人工机械设备信息参考价"
                                     % (y, m.group(2)),
                     "issue": "%sQ%d" % (y, q),
                     "publish_date": None, "dir": base, "files": [fp],
                     "identifiable": True})
    return rows


def build(root=SRC_ROOT):
    rows = scan_material(root) + scan_labor(root)
    ok = [r for r in rows if r["identifiable"]]
    # 「期」只算真正的一期；说明文件（如 2019-03-28_…编制说明）单列，不充当一期
    mat = [r for r in ok if r["kind"] == KIND_MATERIAL and r.get("is_issue")]
    misc = [r for r in ok if r["kind"] == KIND_MATERIAL and not r.get("is_issue")]
    lab = [r for r in ok if r["kind"] == KIND_LABOR]
    months = sorted({r["period"] for r in mat})
    return {
        "生成时间": None,
        "源根": root,
        "省材料信息价": {
            "期数": len(mat), "期间": months, "期间数": len(months),
            "区间": [months[0] if months else None, months[-1] if months else None],
            "非期目录": [{"目录": os.path.basename(r["dir"]),
                       "文件": [os.path.basename(x) for x in r["files"]]} for r in misc],
        },
        "设区市人工机械季价": {
            "期数": len(lab), "期间": sorted({r["period"] for r in lab}),
            "未识别文件": [os.path.basename(r["files"][0]) for r in rows
                       if r["kind"] == KIND_LABOR and not r["identifiable"]],
        },
        "登记": rows,
        "未识别": [r for r in rows if not r["identifiable"]],
    }


def write(data, out_dir=OUT_DIR):
    os.makedirs(out_dir, exist_ok=True)
    jp = os.path.join(out_dir, "期次登记.json")
    with open(jp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    cp = os.path.join(out_dir, "期次登记.csv")
    with open(cp, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["类型", "期间", "期号", "发布日", "目录", "文件数", "可识别"])
        for r in data["登记"]:
            w.writerow([r["kind"], r["period"] or "", r.get("issue") or "",
                        r["publish_date"] or "", r["dir"], len(r["files"]),
                        "是" if r["identifiable"] else "否"])
    return jp, cp


def find(period, data=None):
    """按期间查期次（`2021-06` 或 `2021Q1`）；查不到返回 None——**不跨期**。"""
    data = data or build()
    for r in data["登记"]:
        if r["identifiable"] and r.get("is_issue", True) and r["period"] == period:
            return r
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", help="查某期间，如 2021-06 / 2021Q1")
    ap.add_argument("--root", default=SRC_ROOT)
    a = ap.parse_args()
    data = build(a.root)
    jp, cp = write(data)
    m, lb = data["省材料信息价"], data["设区市人工机械季价"]
    print("省材料信息价 %d 期（%s ~ %s，覆盖 %d 个自然月），设区市季价 %d 期（%s ~ %s）"
          % (m["期数"], m["区间"][0], m["区间"][1], m["期间数"],
             lb["期数"], lb["期间"][0] if lb["期间"] else "-",
             lb["期间"][-1] if lb["期间"] else "-"))
    if data["未识别"]:
        print("未识别 %d 条（不猜期次）：%s" % (
            len(data["未识别"]),
            "；".join(os.path.basename(r["files"][0])[:40] for r in data["未识别"][:5])))
    print("REG=%s" % jp)
    print("CSV=%s" % cp)
    if a.check:
        r = find(a.check, data)
        print("CHECK %s → %s" % (a.check, r["period_label"] if r else "无此期（不得跨期顶）"))
        return 0 if r else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
