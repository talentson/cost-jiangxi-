# -*- coding: utf-8 -*-
"""离线导出诊断包（不需要 Web 服务在跑）。

用法：
  & 'D:\\工作\\audit\\.venv\\Scripts\\python.exe' D:\\dsh\\计价软件\\tools\\web\\export_diag.py
产物：<workspace>\\out\\diagnostics\\诊断包_<时间戳>.zip
内容：MANIFEST / env / health / projects / onboarding / 最近错误日志 / 界面动作留痕。
不含：gld.sqlite、project.db、报表产物原件。
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import app  # noqa: E402


def main():
    res = app._diag_write({"source": "export_diag.py",
                           "argv": sys.argv[1:],
                           "note": "离线导出：Web 服务未参与"})
    print(json.dumps(res, ensure_ascii=False, indent=2))
    print("")
    print("DIAG_SAVED=%s" % res["path"])
    print("提示：把这个 zip 直接发给维护者；它不含定额库与工程库原件。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
