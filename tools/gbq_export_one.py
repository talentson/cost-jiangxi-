# -*- coding: utf-8 -*-
"""单本全自动导表-09：一条命令从「启动 GBQ4」到「产物入目录并校验」。

用法：python tools/gbq_export_one.py <工程.GBQ4> <输出目录> [--rows 5,6,7]
"""
from __future__ import annotations

import os
import subprocess
import sys
import time

sys.path.insert(0, r"D:/dsh/计价软件")
import importlib.util  # noqa: E402

_spec = importlib.util.spec_from_file_location("g9", r"D:/dsh/计价软件/tools/gbq_export09.py")
g9 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(g9)

sys.path[:0] = [r"D:/dsh/计价软件/_pylibs2", r"D:/dsh/计价软件/_pylibs2/win32",
                r"D:/dsh/计价软件/_pylibs2/win32/lib"]
try:
    os.add_dll_directory(r"D:/dsh/计价软件/_pylibs2/pywin32_system32")
except Exception:
    pass
import win32api            # noqa: E402
import win32con            # noqa: E402
import win32gui            # noqa: E402

DETACHED = 0x00000008


def click(x, y, pause=0.8):
    win32api.SetCursorPos((int(x), int(y)))
    time.sleep(0.2)
    win32api.mouse_event(2, 0, 0, 0, 0)
    time.sleep(0.08)
    win32api.mouse_event(4, 0, 0, 0, 0)
    time.sleep(pause)


def uia_center(hwnd, name):
    try:
        from pywinauto import Application
        w = Application(backend="uia").connect(handle=hwnd, timeout=8).window(handle=hwnd)
        for d in w.descendants():
            if (d.window_text() or "").strip() == name:
                r = d.rectangle()
                if r.width() > 0:
                    return ((r.left + r.right) // 2, (r.top + r.bottom) // 2)
    except Exception:
        pass
    return None


def export_selected(xl, rows=(5, 6, 7)):
    left, top = win32gui.GetWindowRect(xl)[:2]
    c = uia_center(xl, "全不选")
    if c:
        click(*c, 1.2)
    for r in rows:
        click(left + 363, top + 107 + (r - 1) * 16, 0.6)
    time.sleep(0.8)
    c = uia_center(xl, "导出选中表") or (left + 498, top + 268)
    click(*c, 2.0)


def choose_folder(out_dir):
    h = None
    for _ in range(24):
        h = win32gui.FindWindow("#32770", "浏览文件夹")
        if h:
            break
        time.sleep(0.5)
    if not h:
        return False
    os.makedirs(out_dir, exist_ok=True)
    edit = btn = None

    def cb(x, _):
        nonlocal edit, btn
        cls = win32gui.GetClassName(x)
        if cls == "Edit":
            edit = x
        if cls == "Button" and win32gui.GetWindowText(x) == "确定":
            btn = x

    win32gui.EnumChildWindows(h, cb, None)
    if edit:
        win32gui.SendMessage(edit, win32con.WM_SETTEXT, 0, out_dir)
        time.sleep(0.6)
    if btn:
        try:
            win32gui.SendMessage(h, win32con.WM_COMMAND, 1, btn)
        except Exception:
            pass
    time.sleep(3)
    tp = win32gui.FindWindow("#32770", "提示")
    if tp:
        f = []
        win32gui.EnumChildWindows(
            tp, lambda x, _: f.append(x) if win32gui.GetWindowText(x).startswith("确定") else None, None)
        for x in f:
            try:
                win32gui.PostMessage(x, win32con.BM_CLICK, 0, 0)
            except Exception:
                pass
    time.sleep(8)
    return True


def main() -> int:
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    src, out_dir = sys.argv[1], sys.argv[2]
    rows = tuple(int(x) for x in (sys.argv[sys.argv.index("--rows") + 1].split(",")
                                  if "--rows" in sys.argv else ["5", "6", "7"]))
    g9.cleanup_forms()
    subprocess.run(["taskkill", "/IM", "GBQ4.exe", "/F"], capture_output=True)
    time.sleep(2)
    subprocess.Popen([g9.GBQ4, src], creationflags=DETACHED,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if not g9.handle_dialogs(time.time() + 120):
        print("FAIL 工程未能打开")
        return 1
    main_w = win32gui.FindWindow("TGBQ4MainForm", None)
    try:
        win32gui.ShowWindow(main_w, win32con.SW_MAXIMIZE)
        time.sleep(1.5)
    except Exception:
        pass
    if not g9.open_report():
        print("FAIL 报表窗体未打开")
        return 1
    time.sleep(3)
    g9.expand_report_nodes()
    time.sleep(1.5)
    xl = g9._open_excel_form()
    if not xl:
        print("FAIL 导出对话框未打开")
        return 1
    export_selected(xl, rows)
    if not choose_folder(out_dir):
        print("FAIL 未出现选择文件夹对话框")
        return 1
    xls = g9.collect_recent_xls(out_dir)
    if not xls:
        print("FAIL 未找到导出文件")
        return 1
    ok = g9.has_table09(xls)
    print("OK" if ok else "NO_T09", xls, os.path.getsize(xls) // 1024, "KB")
    return 0 if ok else 3


if __name__ == "__main__":
    raise SystemExit(main())
