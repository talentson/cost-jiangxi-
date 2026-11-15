# -*- coding: utf-8 -*-
"""13 本审核书总造价口径页（/api/real_defects）自测。

契约（2026-11-10 更正后）：13 本 v3 总造价均为**下浮后金额**；
1.03005 = 1.09（税金）× 0.945（下浮 5.5%），6,607,803.49 是下浮额不是少计税额；
下浮系数依据未取得 → 界面只显示「依据待核实」，不作合法/不当认定。

用法：& 'D:\\工作\\audit\\.venv\\Scripts\\python.exe' D:\\dsh\\计价软件\\tools\\web\\selftest_defects.py
退出码 0 = 全过。
"""
import io
import os
import sys

os.environ["PYTHONUTF8"] = "1"
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", line_buffering=True)
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from fastapi.testclient import TestClient  # noqa: E402

import app  # noqa: E402

OK, BAD = [], []


def chk(name, cond, detail=""):
    (OK if cond else BAD).append(name)
    print("%-50s %s %s" % (name, "PASS" if cond else "FAIL", "" if cond else detail))


c = TestClient(app.app)

r = c.get("/api/real_defects")
chk("real_defects 200", r.status_code == 200, str(r.status_code))
d = r.json() if r.status_code == 200 else {}

if d:
    rows = d.get("rows") or []
    chk("13 本审核书入册", d.get("本数") == 13 and len(rows) == 13,
        "本数=%s rows=%s" % (d.get("本数"), len(rows)))
    chk("13 本 v3 总造价=下浮后金额", d.get("下浮后金额本数") == 13, str(d.get("下浮后金额本数")))
    chk("下浮系数已全部登记（未登记=0）", d.get("未登记下浮本数") == 0, str(d.get("未登记下浮本数")))

    v3 = float(d.get("v3总造价合计") or 0)
    pre = float(d.get("下浮前合计") or 0)
    cut = float(d.get("下浮额合计") or 0)
    chk("下浮后合计 113,534,078.10", abs(v3 - 113534078.10) < 0.005, "%.2f" % v3)
    chk("下浮前合计 120,141,881.59", abs(pre - 120141881.59) < 0.005, "%.2f" % pre)
    chk("下浮额 6,607,803.49（不是少计税）", abs(cut - 6607803.49) < 0.005, "%.2f" % cut)
    chk("下浮后 = 下浮前 × 0.945", abs(v3 - pre * 0.945) < 0.5, "%.2f vs %.2f" % (v3, pre * 0.945))
    chk("下浮额 = 下浮前 − 下浮后", abs(cut - (pre - v3)) < 0.5, "%.2f" % (cut - (pre - v3)))

    chk("已撤销「混口径/少计」定性（corrected 字段）",
        "撤销" in (d.get("corrected") or "") and "0.945" in (d.get("corrected") or ""),
        str(d.get("corrected"))[:80])
    chk("note 写明 1.03005=1.09×0.945 与依据待核实",
        "1.03005" in (d.get("note") or "") and "待核实" in (d.get("note") or ""),
        str(d.get("note"))[:80])
    chk("每行带下浮系数与状态", all(x.get("下浮系数") or x.get("下浮") or x.get("状态")
                                 for x in rows), str((rows[0] if rows else {}).keys()))

# 合盛路直价口径仍须可读（下浮依据待核实）
proj = r"D:\dsh\计价软件\out\projects\real\白改黑-合盛路"
p = c.get("/api/project", params={"regime": "2013", "dir": proj})
chk("合盛路 project 200", p.status_code == 200, str(p.status_code))
if p.status_code == 200:
    dr = (p.json() or {}).get("direct") or {}
    chk("合盛路直价 下浮前/下浮后", dr.get("total") == "9699371.21"
        and str(dr.get("下浮前总造价")) == "10263884.88",
        "%s / %s" % (dr.get("total"), dr.get("下浮前总造价")))
    chk("合盛路总造价状态标下浮依据待核实",
        "待核实" in (dr.get("总造价状态") or ""), str(dr.get("总造价状态"))[:60])

html = c.get("/").text
chk("UI 含口径页 tab", 'data-tab="defects"' in html and "pane-defects" in html)

print("")
print("WEB_DEFECTS_SELFTEST=%s pass=%d fail=%d" % ("PASS" if not BAD else "FAIL", len(OK), len(BAD)))
if BAD:
    print("FAILED: " + ", ".join(BAD))
sys.exit(0 if not BAD else 1)
