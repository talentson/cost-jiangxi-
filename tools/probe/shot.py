# -*- coding: utf-8 -*-
"""截取计价软件主窗口（PrintWindow），用于界面结构分析。"""
import os
import sys

_base = r"D:/dsh/计价软件/_pylibs2"
os.add_dll_directory(os.path.join(_base, "pywin32_system32"))
sys.path[:0] = [_base, os.path.join(_base, "win32"), os.path.join(_base, "win32", "lib")]
sys.stdout.reconfigure(encoding="utf-8")

import win32con
import win32gui
import win32process
from PIL import ImageGrab

def shot(hwnd, path):
    """置前后按窗口矩形抓屏（不依赖 win32ui）。"""
    try:
        win32gui.ShowWindow(hwnd, win32con.SW_MAXIMIZE)
        win32gui.SetForegroundWindow(hwnd)
    except Exception:
        pass
    import time
    time.sleep(0.6)
    left, top, right, bot = win32gui.GetWindowRect(hwnd)
    img = ImageGrab.grab(bbox=(left, top, right, bot))
    img.save(path)
    return img.size


def main():
    pid_filter = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    out_dir = sys.argv[2] if len(sys.argv) > 2 else "out/shots"
    os.makedirs(out_dir, exist_ok=True)
    found = []

    def cb(hwnd, _):
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        if win32gui.IsWindowVisible(hwnd) and (not pid_filter or pid == pid_filter):
            t = win32gui.GetWindowText(hwnd)
            if t and win32gui.GetWindowRect(hwnd)[2] - win32gui.GetWindowRect(hwnd)[0] > 300:
                found.append((hwnd, t))

    win32gui.EnumWindows(cb, None)
    for i, (hwnd, title) in enumerate(found[:6]):
        safe = "".join(ch for ch in title if ch.isalnum() or ch in " _-")[:40] or "win"
        p = os.path.join(out_dir, "%02d_%s.png" % (i, safe))
        try:
            w, h = shot(hwnd, p)
            print("OK %s %dx%d" % (p, w, h))
        except Exception as exc:
            print("FAIL", title, exc)


if __name__ == "__main__":
    main()
