# -*- coding: utf-8 -*-
"""一条命令跑完 PoC 三阶段：生成模板 → 填数导出 → 回读校验。

用法（任意解释器；UNO 脚本内部会自动切到 LibreOffice 自带 Python）：
  D:\\工作\\audit\\.venv\\Scripts\\python.exe tools\\libreoffice\\run_poc.py
  （openpyxl/pymupdf 校验段必须用 venv 解释器，故推荐上面这条）

输出：三阶段各自的完整日志 + 末尾 POC_RESULT。
"""

import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TEMP = os.path.join(os.path.dirname(os.path.dirname(HERE)), "_tmp")


def run(step, script, env):
    path = os.path.join(HERE, script)
    print("\n===== %s: %s =====" % (step, script))
    t0 = time.time()
    p = subprocess.run([sys.executable, path], env=env, capture_output=True)
    out = p.stdout.decode("utf-8", "replace")
    err = p.stderr.decode("utf-8", "replace")
    print(out.rstrip())
    if err.strip():
        print("--- stderr ---")
        print(err.rstrip())
    print("STEP %s rc=%d %.1fs" % (step, p.returncode, time.time() - t0))
    return p.returncode


def main():
    os.makedirs(TEMP, exist_ok=True)
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["TEMP"] = TEMP
    env["TMP"] = TEMP
    # 清残留：占住 profile 的 soffice 会让整条链路断链
    for name in ("soffice.bin.exe", "soffice.exe"):
        subprocess.call(["taskkill", "/F", "/IM", name],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.5)

    steps = [("1/3", "make_template.py"),
             ("2/3", "fill_and_export.py"),
             ("3/3", "verify_outputs.py")]
    codes = [run(tag, script, env) for tag, script in steps]
    ok = all(c == 0 for c in codes)
    out_dir = os.path.join(HERE, "out")
    print("\nOUTPUT_DIR=%s" % out_dir)
    for name in sorted(os.listdir(out_dir)):
        if name == "preview":
            continue
        p = os.path.join(out_dir, name)
        print("  %-34s %d B" % (name, os.path.getsize(p)))
    print("POC_RESULT=%s" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
