# -*- coding: utf-8 -*-
"""半自动导表-09：GBQ4 已人工打开到「报表」预览时，本脚本只做「勾表 + 导出」。

用法：
    python tools/gbq_tick_export.py <输出目录> [--rows 5,6,7] [--dry]

为什么单独一个脚本：全自动（开工程→免责声明→报表）在多任务机器上不稳；
把最脆的启动段交给人，剩下的勾选与导出交给脚本，成功率最高。

已验证的几何（1440p、GBQ4 最大化）：
- 导出对话框 TGBQ4ReportToExcelForm 左上角 (1002,471)，尺寸 557×499
- 复选框列 x = 左 + 363；行 1 中心 y = 上 + 107，行距 16
- `全选` 按钮 (左+511, 上+107) 不可靠（点了不变真），改用逐行点复选框
- `导出选中表` (左+511, 上+324)
"""
from __future__ import annotations

import os
import sys
import time

sys.path[:0] = [r"D:/dsh/计价软件/_pylibs2", r"D:/dsh/计价软件/_pylibs2/win32",
                r"D:/dsh/计价软件/_pylibs2/win32/lib"]
try:
    os.add_dll_directory(r"D:/dsh/计价软件/_pylibs2/pywin32_system32")
except Exception:
    pass
import win32api          # noqa: E402
import win32con          # noqa: E402
import win32gui          # noqa: E402

XL = "TGBQ4ReportToExcelForm"
BROWSE = "#32770"


def click(x, y, pause=0.7):
    win32api.SetCursorPos((int(x), int(y)))
    time.sleep(0.2)
    win32api.mouse_event(2, 0, 0, 0, 0)
    time.sleep(0.08)
    win32api.mouse_event(4, 0, 0, 0, 0)
    time.sleep(pause)


def row_y(top, index):
    """index 从 1 开始（第 1 行 = 封面）。"""
    return top + 107 + (index - 1) * 16


def main() -> int:
    out_dir = sys.argv[1] if len(sys.argv) > 1 else ""
    rows = [int(x) for x in (sys.argv[sys.argv.index("--rows") + 1].split(",")
                             if "--rows" in sys.argv else ["5", "6", "7"])]
    dry = "--dry" in sys.argv
    xl = win32gui.FindWindow(XL, None)
    if not xl:
        print("请先在 GBQ4 里打开工程 → 报表 → 批量导出到 Excel，再运行本脚本")
        return 2
    try:
        win32gui.SetForegroundWindow(xl)
    except Exception:
        pass
    time.sleep(0.6)
    left, top = win32gui.GetWindowRect(xl)[:2]
    print("对话框 %s 左上 (%d,%d)" % (xl, left, top))
    for r in rows:
        click(left + 363, row_y(top, r))
        print("  勾选第 %d 行 y=%d" % (r, row_y(top, r)))
    if dry:
        print("dry：已勾选，未导出")
        return 0
    click(left + 511, top + 324, 2.0)          # 导出选中表
    h = None
    for _ in range(20):
        h = win32gui.FindWindow(BROWSE, "浏览文件夹")
        if h:
            break
        time.sleep(0.5)
    if not h:
        print("未出现选择文件夹对话框（可能已在导出或勾选未生效）")
        return 1
    edit = btn = None

    def cb(x, _):
        nonlocal edit, btn
        cls = win32gui.GetClassName(x)
        if cls == "Edit":
            edit = x
        if cls == "Button" and win32gui.GetWindowText(x) == "确定":
            btn = x

    win32gui.EnumChildWindows(h, cb, None)
    if out_dir and edit:
        win32gui.SendMessage(edit, win32con.WM_SETTEXT, 0, out_dir)
        time.sleep(0.5)
    if btn:
        win32gui.PostMessage(btn, win32con.BM_CLICK, 0, 0)
    time.sleep(10)
    t = win32gui.FindWindow(BROWSE, "提示")
    if t:
        f = []
        win32gui.EnumChildWindows(
            t, lambda x, _: f.append(x) if win32gui.GetWindowText(x).startswith("确定") else None, None)
        for x in f:
            win32gui.PostMessage(x, win32con.BM_CLICK, 0, 0)
    print("导出已提交")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
