# -*- coding: utf-8 -*-
"""同一份样本上，把 53 与 64 两个数各自复算出来，判定是「口径不同」还是「真差异」。

路径 A：tools\import_\gbq4_table09.export_table09 → n_bill_codes / n_quota_nos（内部用 set → 去重）
路径 B：tools\pricing_cli import（挂定额）→ bills[].quotas（计行）
"""
import json
import subprocess
import sys
from pathlib import Path

WS = Path(r"D:\dsh\计价软件")
sys.path.insert(0, str(WS))
SRC = WS / "samples" / "nas_工程样本" / "建筑工程.xls"
TMP = Path(r"D:\dsh\_tmp\_cmp5364")
TMP.mkdir(parents=True, exist_ok=True)

# ---------- 路径 A
from tools.import_.gbq4_table09 import export_table09  # noqa: E402
xlsx = TMP / "t09.xlsx"
if xlsx.exists():
    xlsx.unlink()
res = export_table09(str(SRC), str(xlsx))
print("路径A export_table09：bills=%d quotas=%d sheet=%s"
      % (res.n_bill_codes, res.n_quota_nos, res.sheet_title))

# ---------- 路径 B
out_json = TMP / "imp.json"
proj = TMP / "proj"
cmd = [sys.executable, str(WS / "tools" / "pricing_cli.py"), "import", str(SRC),
       "--out", str(out_json)]
if proj.exists():
    cmd += ["--dir", str(proj)]
r = subprocess.run(cmd, cwd=str(WS), capture_output=True, text=True,
                   encoding="utf-8", errors="replace")
print("路径B rc=%s" % r.returncode)
if r.returncode != 0:
    print("  stdout尾:", (r.stdout or "")[-300:])
    print("  stderr尾:", (r.stderr or "")[-300:])
d = json.loads(out_json.read_text(encoding="utf-8"))
print("路径B json 顶层键：%s" % list(d.keys()))
units = d.get("units") or []
print("路径B 单位工程数 =", len(units))
if not units:
    print("  空 units，无法计数")
    sys.exit(3)
u0 = units[0]
print("  units[0] 键 =", list(u0.keys()))
bills = []
for sec in (u0.get("sections") or []):
    for b in (sec.get("bills") or []):
        bills.append(b)
print("路径B 清单数 =", len(bills))
if bills:
    print("  bills[0] 键 =", list(bills[0].keys()))
rows = 0
codes = []
all_keys = set()
for b in bills:
    qs = b.get("quotas") or []
    rows += len(qs)
    for q in qs:
        all_keys |= set(q.keys())
        codes.append(q.get("quota") or q.get("quota_no") or q.get("code")
                     or q.get("no") or q.get("quota_code") or q.get("编号"))
print("路径B 挂接行数 =", rows)
print("路径B quota 字典的键（并集）= %s" % sorted(all_keys))
print("路径B 去重后的定额编号种类 =", len(set(codes)))
print("路径B 定额编号（前 12）：", codes[:12])
print()
print("A 去重种类 =", res.n_quota_nos, " ｜ B 去重种类 =", len(set(codes)),
      "｜ B 行数 =", rows)
print("A == B去重 ？", res.n_quota_nos == len(set(codes)))
print("A == B行数 ？", res.n_quota_nos == rows)
print("清单数一致？", res.n_bill_codes == len(bills))
