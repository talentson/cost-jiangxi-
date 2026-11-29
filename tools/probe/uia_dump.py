# -*- coding: utf-8 -*-
"""导出某个计价软件窗口的 UI 结构（菜单/工具栏/面板/树），用于对标分析。

用法：python tools/probe/uia_dump.py <exe路径> <输出txt> [等待秒数]
"""
import subprocess
import sys
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
_base = r"D:/dsh/计价软件/_pylibs2"
import os
os.add_dll_directory(os.path.join(_base, "pywin32_system32"))
sys.path[:0] = [_base, os.path.join(_base, "win32"), os.path.join(_base, "win32", "lib")]

import win32gui
import win32process
import uiautomation as auto


def walk(ctrl, depth=0, out=None, max_depth=12):
    if out is None:
        out = []
    if depth > max_depth:
        return out
    try:
        name = (ctrl.Name or "").strip().replace("\n", " ")[:60]
        ctype = ctrl.ControlTypeName
        if name or ctype in ("MenuBarControl", "ToolBarControl", "PaneControl", "TreeControl"):
            out.append("%s%s [%s] %s" % ("  " * depth, ctype, ctrl.ClassName or "", name))
    except Exception:
        return out
    try:
        for child in ctrl.GetChildren():
            walk(child, depth + 1, out, max_depth)
    except Exception:
        pass
    return out


def main() -> int:
    exe = sys.argv[1]
    out_path = sys.argv[2]
    wait = int(sys.argv[3]) if len(sys.argv) > 3 else 25
    args = sys.argv[4:] if len(sys.argv) > 4 else []
    proc = subprocess.Popen([exe] + args, creationflags=8)   # DETACHED
    time.sleep(wait)
    lines = ["# %s" % exe, "pid=%d" % proc.pid, ""]
    # 找该进程所有顶层窗口
    found = []

    def cb(hwnd, _):
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        if pid == proc.pid and win32gui.IsWindowVisible(hwnd):
            found.append(hwnd)

    win32gui.EnumWindows(cb, None)
    for hwnd in found:
        title = win32gui.GetWindowText(hwnd)
        lines.append("## 窗口: %s (%s)" % (title, hwnd))
        try:
            ctrl = auto.ControlFromHandle(hwnd)
            lines.extend(walk(ctrl))
        except Exception as exc:
            lines.append("  UIA 失败: %s" % exc)
    Path(out_path).write_text("\n".join(lines), encoding="utf-8")
    print("窗口数", len(found), "→", out_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
