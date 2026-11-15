# -*- coding: utf-8 -*-
"""逐个跑 6 个已挂闸门的生成器，确认是「拒绝执行」而不是「静默出旧数」。

做法：跑前记录 _gate 下所有文件的 (大小, mtime)，跑完再记一次；同时抓 stdout/exit。
判据：ARCHIVED 出现在输出里 + 退出码 0 + _gate 指纹零变化 = 真拒绝；否则报警。
"""
import hashlib, os, subprocess, sys
sys.stdout.reconfigure(encoding="utf-8")

WS = r"D:\dsh\计价软件"
GATE = os.path.join(WS, "out", "信息价", "_gate")
PY = r"D:\工作\audit\.venv\Scripts\python.exe"
SCRIPTS = [
    ("t05_variant.py", os.path.join(WS, "tools", "info_price", "t05_variant.py")),
    ("write_t05_plan.py", os.path.join(WS, "tools", "info_price", "write_t05_plan.py")),
    ("update_t05_plan.py", os.path.join(WS, "tools", "info_price", "update_t05_plan.py")),
    ("fix_t05_sign.py", os.path.join(WS, "tools", "info_price", "fix_t05_sign.py")),
    ("write_evidence_note.py", os.path.join(WS, "tools", "info_price", "write_evidence_note.py")),
    ("variant_no_roundnail.py", os.path.join(WS, "tools", "variant_no_roundnail.py")),
]


def snap():
    out = {}
    for dp, _, fs in os.walk(GATE):
        for f in fs:
            p = os.path.join(dp, f)
            try:
                st = os.stat(p)
                out[os.path.relpath(p, GATE)] = (st.st_size, round(st.st_mtime, 3))
            except OSError:
                pass
    return out


env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8",
           TEMP=os.path.join(WS, "_tmp"), TMP=os.path.join(WS, "_tmp"))
env.pop("T05_ALLOW_ARCHIVE_REGEN", None)

before = snap()
print("跑前 _gate 文件数 %d\n" % len(before))
rows = []
for name, path in SCRIPTS:
    if not os.path.exists(path):
        rows.append((name, "缺文件", "", "", ""))
        continue
    r = subprocess.run([PY, "-X", "utf8", path], capture_output=True, timeout=300, cwd=WS, env=env)
    out = (r.stdout or b"").decode("utf-8", "replace") + (r.stderr or b"").decode("utf-8", "replace")
    head = [l for l in out.strip().splitlines() if l.strip()][:2]
    rows.append((name, r.returncode, "ARCHIVED" if "ARCHIVED" in out else "（未见 ARCHIVED）",
                 " | ".join(head)[:150], "ERR" if "Traceback" in out else ""))
    print("== %-24s exit=%s  %s" % (name, r.returncode, "ARCHIVED" if "ARCHIVED" in out else "未拒停"))
    for l in head:
        print("     " + l[:140])

after = snap()
changed = [(k, before.get(k), after.get(k)) for k in set(before) | set(after) if before.get(k) != after.get(k)]
print("\n_gate 文件数 %d → %d；指纹变化 %d 个" % (len(before), len(after), len(changed)))
for c in changed[:10]:
    print("   ", c)

ok = (all(r[2] == "ARCHIVED" and r[1] == 0 for r in rows) and not changed)
print("\n总判定：%s" % ("6/6 真拒绝执行、零落盘 → PASS" if ok else "有脚本未拒停或落了盘 → FAIL"))
sys.exit(0 if ok else 1)
