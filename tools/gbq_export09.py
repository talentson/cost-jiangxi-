# -*- coding: utf-8 -*-
"""GBQ4 自动导出「投标方报表」（含表-09 综合单价分析表）到指定目录。

流程：启动 → 免责声明(BM_CLICK 已阅/直接打开) → 确认(否)/提示(确定) → 报表 →
      全选 → 导出选中表 → 选择目录 → 完成。全程用控件消息 + 真实鼠标，不猜坐标。
用法：python tools/gbq_export09.py <工程.GBQ4> <输出目录> [--keep-open]
"""
from __future__ import annotations

import ctypes
import os
import subprocess
import sys
import time

T = r"D:/dsh/计价软件/_pylibs2"
sys.path[:0] = [T, T + "/win32", T + "/win32/lib", T + "/pythonwin"]
os.add_dll_directory(T + "/pywin32_system32")
sys.stdout.reconfigure(encoding="utf-8")
import win32api
import win32con
import win32gui
import win32process

GBQ4 = r"D:\Program Files (x86)\GrandSoft\GBQ\4.0\Bin\GBQ4.exe"


def quiet_shell():
    """把会抢焦点的其它窗口最小化（浏览器/下载器/聊天），避免点击被截走。"""
    keep = {"Progman", "Shell_TrayWnd", "Windows.UI.Core.CoreWindow", "TGBQ4MainForm",
            "TGBQ4JobReportBatchPreviewForm", "TGBQ4ReportToExcelForm", "#32770"}
    killed = 0
    def cb(h, _):
        nonlocal killed
        try:
            if not win32gui.IsWindowVisible(h):
                return
            cls = win32gui.GetClassName(h)
            if cls in keep or "GBQ4" in cls:
                return
            r = win32gui.GetWindowRect(h)
            if r[2] - r[0] < 400:
                return
            win32gui.ShowWindow(h, win32con.SW_MINIMIZE)
            killed += 1
        except Exception:
            pass
    win32gui.EnumWindows(cb, None)
    return killed


def activate(h):
    fg = win32gui.GetForegroundWindow()
    u32 = ctypes.windll.user32
    a, b = (win32process.GetWindowThreadProcessId(h)[0],
            win32process.GetWindowThreadProcessId(fg)[0])
    u32.AttachThreadInput(a, b, True)
    try:
        win32gui.SetForegroundWindow(h)
    except Exception:
        pass
    time.sleep(0.6)
    u32.AttachThreadInput(a, b, False)


def click(x, y, pause=1.0):
    win32api.SetCursorPos((int(x), int(y)))
    time.sleep(0.22)
    win32api.mouse_event(2, 0, 0, 0, 0)
    time.sleep(0.08)
    win32api.mouse_event(4, 0, 0, 0, 0)
    time.sleep(pause)


def click_child(parent, text):
    """按前缀匹配按钮文字（Delphi 常见「否(N)」「确定(O)」写法）。"""
    found = []
    win32gui.EnumChildWindows(
        parent,
        lambda x, _: found.append(x) if win32gui.GetWindowText(x).strip().startswith(text) else None,
        None)
    for h in found:
        win32gui.PostMessage(h, win32con.BM_CLICK, 0, 0)
        time.sleep(0.8)
    return bool(found)


def handle_dialogs(deadline):
    """处理启动期三类弹窗，返回是否已进入工程主界面。"""
    while time.time() < deadline:
        d = win32gui.FindWindow("TGBQ4TaxAdjustWarningForm", None)
        if d:
            click_child(d, "已阅")
            click_child(d, "直接打开")
            time.sleep(1.5)
        c = win32gui.FindWindow("#32770", "确认")
        if c:
            click_child(c, "否")
            time.sleep(1.5)
        t = win32gui.FindWindow("#32770", "提示")
        if t:
            click_child(t, "确定")
            time.sleep(1.5)
        g = win32gui.FindWindow("TGBQ4MainForm", None)
        if g and ("清单计价" in win32gui.GetWindowText(g) or "定额计价" in win32gui.GetWindowText(g)):
            return True
        time.sleep(1.0)
    return False


def wait_window(cls, timeout=15.0):
    end = time.time() + timeout
    while time.time() < end:
        if win32gui.FindWindow(cls, None):
            return True
        time.sleep(0.5)
    return False


def open_report():
    main = win32gui.FindWindow("TGBQ4MainForm", None)
    if not main:
        return False
    try:
        win32gui.ShowWindow(main, win32con.SW_MAXIMIZE)
        time.sleep(1.0)
    except Exception:
        pass
    activate(main)
    time.sleep(1.0)
    # 1) 优先 UIA 精确定位
    try:
        from pywinauto import Application
        app = Application(backend="uia").connect(handle=main, timeout=8)
        w = app.window(handle=main)
        for b in w.descendants(control_type="Button"):
            if (b.window_text() or "").strip() == "报表":
                r = b.rectangle()
                click((r.left + r.right) // 2, (r.top + r.bottom) // 2, 1.0)
                if wait_window("TGBQ4JobReportBatchPreviewForm"):
                    return True
    except Exception as exc:
        print("UIA 定位报表失败：", exc.__class__.__name__)
    # 2) 坐标兜底（最大化后工具栏固定）
    for pt in ((916, 63), (920, 60), (900, 63)):
        click(*pt, 1.0)
        if wait_window("TGBQ4JobReportBatchPreviewForm"):
            return True
    return False


def export_all(out_dir, combo_idx=0):
    rep = win32gui.FindWindow("TGBQ4JobReportBatchPreviewForm", None)
    if not rep:
        return False
    activate(rep)
    click(330, 37, 3.0)     # 批量导出到 Excel
    xl = win32gui.FindWindow("TGBQ4ReportToExcelForm", None)
    if not xl:
        return False
    activate(xl)
    set_report_type(xl, combo_idx)
    click_child(xl, "全选")
    time.sleep(1.0)
    click_child(xl, "导出选中表")
    time.sleep(4.0)
    h = win32gui.FindWindow("#32770", "浏览文件夹")
    if not h:
        return False
    edit = btn = None
    def cb(x, _):
        nonlocal edit, btn
        cls = win32gui.GetClassName(x)
        if cls == "Edit":
            edit = x
        if cls == "Button" and win32gui.GetWindowText(x) == "确定":
            btn = x
    win32gui.EnumChildWindows(h, cb, None)
    win32gui.SendMessage(edit, win32con.WM_SETTEXT, 0, out_dir)
    time.sleep(0.4)
    win32gui.PostMessage(btn, win32con.BM_CLICK, 0, 0)
    time.sleep(8.0)
    t = win32gui.FindWindow("#32770", "提示")
    if t:
        click_child(t, "确定")
    return True


def main() -> int:
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    src, out = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)
    ok_open = False
    for attempt in range(1, 4):
        subprocess.run(["taskkill", "/IM", "GBQ4.exe", "/F"], capture_output=True)
        if attempt == 1:
            pass  # quiet_shell disabled for debug
        time.sleep(2)
        subprocess.Popen([GBQ4, src])
        ok_open = handle_dialogs(time.time() + 120)
        if ok_open:
            break
        print("第 %d 次启动未成功，重试" % attempt)
        time.sleep(3)
    if not ok_open:
        print("FAIL 未能打开工程（已重试 3 次）")
        return 1
    print("工程已打开:", win32gui.GetWindowText(win32gui.FindWindow("TGBQ4MainForm", None))[:50])
    if not open_report():
        print("FAIL 未找到报表按钮")
        return 1
    print("报表窗体:", bool(win32gui.FindWindow("TGBQ4JobReportBatchPreviewForm", None)))
    nodes = [d.window_text().strip() for d in _uia_items(win32gui.FindWindow("TGBQ4JobReportBatchPreviewForm", None))
             if d.rectangle().width() > 0]
    if not any(n in ("投标方", "招标控制价") for n in nodes):
        print("SKIP 该工程报表树无投标方/招标控制价节点（无表-09）")
        return 2
    print("展开节点:", expand_report_nodes())
    ticked = tick_tree_items()
    print("勾选表数:", ticked)
    ok = False
    for idx in range(0, 4):
        ok = export_all(out, idx)
        if not ok:
            print("导出未执行，combo", idx)
            continue
        xls = find_xls(out)
        good = bool(xls) and has_table09(xls)
        print("combo %d -> %s 表-09=%s" % (idx, os.path.basename(xls or "-"), good))
        if good:
            return 0
        # 关闭导出窗体，换下一个报表类型重试
        xlf = win32gui.FindWindow("TGBQ4ReportToExcelForm", None)
        if xlf:
            click_child(xlf, "关闭")
        time.sleep(1.5)
    print("未取得含表-09 的导出件")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
