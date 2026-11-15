# -*- coding: utf-8 -*-
"""伪行剔除清单：对比 csv_v2（修前，含注记误取价）与 csv_v3（修后），
列出被剔除的行：期次｜页｜行序号｜原格价格（被误取的数字）｜剔除原因。
输出：_gate/伪行剔除清单.csv（供回答「这一期为什么少了 N 行」）
"""
import csv, glob, os, sys
from collections import Counter
sys.stdout.reconfigure(encoding="utf-8")
WS = r"D:\dsh\计价软件"
V2 = os.path.join(WS, "out", "信息价", "csv_v2")
V3 = os.path.join(WS, "out", "信息价", "csv_v3")
OUT = os.path.join(WS, "out", "信息价", "_gate", "伪行剔除清单.csv")


def key(r):
    return (r.get("页码", ""), r.get("序号", ""), r.get("材料名称", ""), r.get("规格型号", ""),
            r.get("单位", ""), r.get("城市", ""), str(round(float(r.get("价格") or 0), 2)))


out, n = [], 0
for p in sorted(glob.glob(os.path.join(V3, "*.csv"))):
    issue = os.path.basename(p)[:-4]
    old = os.path.join(V2, issue + ".csv")
    if not os.path.exists(old):
        continue
    k3 = Counter(key(r) for r in csv.DictReader(open(p, encoding="utf-8-sig")))
    for r in csv.DictReader(open(old, encoding="utf-8-sig")):
        k = key(r)
        if k3.get(k, 0) > 0:
            k3[k] -= 1
            continue
        try:
            pv = float(r.get("价格") or 0)
        except ValueError:
            pv = 0
        why = "整格非纯数字被当价（注记/年份/月份）" if pv in (4.0, 6.0, 2026.0) else "整格非纯数字被当价"
        out.append(dict(期次=issue, 页=r.get("页码", ""), 行序号=r.get("序号", ""), 材料名称=r.get("材料名称", ""),
                        规格=r.get("规格型号", ""), 单位=r.get("单位", ""), 城市=r.get("城市", ""),
                        误取数字=pv, 原格文本说明="含「详见…年…月…补充地材」类交叉引用注记（原格文本未留，需回原图）",
                        剔除原因=why))
        n += 1
os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(out[0].keys()) if out else ["期次"])
    w.writeheader()
    w.writerows(out)
c = Counter(x["期次"][:22] for x in out)
print("伪行 %d 条 -> %s" % (n, OUT))
print("误取数字分布：", Counter(x["误取数字"] for x in out).most_common(8))
print("涉及期数 %d；前 6 期：%s" % (len(c), c.most_common(6)))
