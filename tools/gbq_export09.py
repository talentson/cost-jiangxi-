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


def _uia_items(hwnd):
    from pywinauto import Application
    app = Application(backend="uia").connect(handle=hwnd, timeout=8)
    return app.window(handle=hwnd).descendants()


def _dblclick(x, y):
    win32api.SetCursorPos((int(x), int(y)))
    time.sleep(0.25)
    for _ in range(2):
        win32api.mouse_event(2, 0, 0, 0, 0)
        win32api.mouse_event(4, 0, 0, 0, 0)
        time.sleep(0.12)
    time.sleep(1.5)


def expand_report_nodes():
    """展开「投标方 / 招标控制价」节点（双击节点文字才有效）。"""
    rep = win32gui.FindWindow("TGBQ4JobReportBatchPreviewForm", None)
    if not rep:
        return 0
    activate(rep)
    n = 0
    for d in _uia_items(rep):
        try:
            nm = (d.window_text() or "").strip()
            r = d.rectangle()
        except Exception:
            continue
        if nm in ("投标方", "招标控制价") and r.width() > 0:
            _dblclick((r.left + r.right) // 2, (r.top + r.bottom) // 2)
            n += 1
    return n


def tick_tree_items(want=("表-08", "表-09")):
    """勾选可见的 表-08/表-09（UIA 取行矩形，点复选框列）。"""
    rep = win32gui.FindWindow("TGBQ4JobReportBatchPreviewForm", None)
    if not rep:
        return 0
    activate(rep)
    n = 0
    for d in _uia_items(rep):
        try:
            nm = (d.window_text() or "").strip()
            r = d.rectangle()
        except Exception:
            continue
        if r.width() == 0 or not nm.startswith(want):
            continue
        try:
            if d.get_toggle_state() == 1:
                continue
        except Exception:
            pass
        click(r.left - 36, (r.top + r.bottom) // 2, 0.7)
        n += 1
    time.sleep(1.0)
    return n


def set_report_type(xl, idx):
    combo = None
    def cb(x, _):
        nonlocal combo
        if win32gui.GetClassName(x) == "TComboBox":
            combo = x
    win32gui.EnumChildWindows(xl, cb, None)
    if combo:
        win32gui.SendMessage(combo, win32con.CB_SETCURSEL, idx, 0)
        time.sleep(0.8)
    return combo


def has_table09(xls_path):
    try:
        import xlrd
        return any("表-09" in n for n in xlrd.open_workbook(xls_path).sheet_names())
    except Exception:
        return False


def collect_recent_xls(out_dir, minutes=5):
    r"""GBQ 有时忽略我们设的目录，把文件写到默认 Documents\<工程名>；这里回收。"""
    import glob
    import shutil
    found = find_xls(out_dir)
    if found:
        return found
    root = os.path.join(os.path.expanduser("~"), "Documents")
    cutoff = time.time() - minutes * 60
    cands = [f for f in glob.glob(os.path.join(root, "**", "*.xls"), recursive=True)
             if os.path.getmtime(f) >= cutoff]
    if not cands:
        return None
    newest = max(cands, key=os.path.getmtime)
    os.makedirs(out_dir, exist_ok=True)
    dest = os.path.join(out_dir, os.path.basename(newest))
    try:
        shutil.move(newest, dest)
    except Exception:
        return newest
    return dest


def find_xls(out_dir):
    for root, _d, files in os.walk(out_dir):
        for f in files:
            if f.lower().endswith(".xls"):
                return os.path.join(root, f)
    return None


def _close_options():
    """关掉可能挡住「导出选中表」的「导出选项」小窗。"""
    rows = []
    def cb(h, _):
        if win32gui.IsWindowVisible(h):
            t = win32gui.GetWindowText(h)
            if t and "导出选项" in t:
                rows.append(h)
    win32gui.EnumWindows(cb, None)
    for h in rows:
        win32gui.PostMessage(h, win32con.WM_CLOSE, 0, 0)
        time.sleep(1.0)
    return len(rows)


def _open_excel_form():
    """点「批量导出到 Excel」按钮（UIA 精确取矩形；坐标兜底 276,36）。"""
    rep = win32gui.FindWindow("TGBQ4JobReportBatchPreviewForm", None)
    if not rep:
        return None
    activate(rep)
    time.sleep(0.8)
    pts = []
    for d in _uia_items(rep):
        try:
            if (d.window_text() or "").strip() == "批量导出到Excel":
                r = d.rectangle()
                if r.width() > 0:
                    pts.append(((r.left + r.right) // 2, (r.top + r.bottom) // 2))
                    break
        except Exception:
            continue
    pts += [(276, 36), (300, 36), (250, 36)]
    for pt in pts:
        click(*pt, 1.5)
        for _ in range(8):
            xl = win32gui.FindWindow("TGBQ4ReportToExcelForm", None)
            if xl:
                return xl
            time.sleep(0.5)
    return None


def click_named(hwnd, name, pause=1.5):
    """在窗体里按控件名找到矩形，用真实鼠标点中心（Delphi 按钮对 BM_CLICK 时灵时不灵）。"""
    for d in _uia_items(hwnd):
        try:
            if (d.window_text() or "").strip() == name:
                r = d.rectangle()
                if r.width() > 0:
                    click((r.left + r.right) // 2, (r.top + r.bottom) // 2, pause)
                    return True
        except Exception:
            continue
    return False


def export_all(out_dir, combo_idx=0):
    xl = _open_excel_form()
    if not xl:
        print("  未打开导出对话框")
        return False
    activate(xl)
    _close_options()
    set_report_type(xl, combo_idx)
    l, t = win32gui.GetWindowRect(xl)[:2]
    click(l + 511, t + 107, 1.5)          # 「全选」
    time.sleep(1.0)
    click(l + 511, t + 324, 2.0)          # 「导出选中表」
    h = None
    for _ in range(20):
        h = win32gui.FindWindow("#32770", "浏览文件夹")
        if h:
            break
        time.sleep(0.5)
    if not h:
        _close_options()
        l2, t2 = win32gui.GetWindowRect(xl)[:2]
        click(l2 + 511, t2 + 324, 2.0)
        for _ in range(20):
            h = win32gui.FindWindow("#32770", "浏览文件夹")
            if h:
                break
            time.sleep(0.5)
    if not h:
        print("  未出现选择文件夹对话框")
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
    time.sleep(10.0)
    t = win32gui.FindWindow("#32770", "提示")
    if t:
        click_child(t, "确定")
    return True


def cleanup_forms():
    """关掉上一次遗留的报表/导出窗体，避免挡住下一次导出。"""
    for cls in ("TGBQ4ReportToExcelForm", "TGBQ4ReportToPDFForm",
                "TGBQ4JobReportBatchPreviewForm"):
        h = win32gui.FindWindow(cls, None)
        if h:
            win32gui.PostMessage(h, win32con.WM_CLOSE, 0, 0)
            time.sleep(1.0)
    _close_options()


def main() -> int:
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    src, out = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)
    cleanup_forms()
    ok_open = False
    for attempt in range(1, 4):
        subprocess.run(["taskkill", "/IM", "GBQ4.exe", "/F"], capture_output=True)
        if attempt == 1:
            print("最小化抢焦点窗口:", quiet_shell())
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
    _main = win32gui.FindWindow("TGBQ4MainForm", None)
    try:
        win32gui.ShowWindow(_main, win32con.SW_RESTORE)
        time.sleep(0.5)
        win32gui.PostMessage(_main, win32con.WM_SYSCOMMAND, win32con.SC_MAXIMIZE, 0)
        time.sleep(2.0)
        if win32gui.GetWindowRect(_main)[2] < 1500:
            win32gui.SetWindowPos(_main, 0, -8, -8, 2576, 1416, 0x0040)
            time.sleep(1.5)
    except Exception as exc:
        print("最大化失败", exc)
    print("工程已打开:", win32gui.GetWindowText(_main)[:50],
          win32gui.GetWindowRect(_main))
    if not open_report():
        print("FAIL 未找到报表按钮")
        return 1
    print("报表窗体:", bool(win32gui.FindWindow("TGBQ4JobReportBatchPreviewForm", None)))
    rep = win32gui.FindWindow("TGBQ4JobReportBatchPreviewForm", None)
    has_node = False
    for _ in range(10):
        names = [(d.window_text() or "").strip() for d in _uia_items(rep)
                 if d.rectangle().width() > 0]
        if any(n in ("投标方", "招标控制价") for n in names):
            has_node = True
            break
        time.sleep(1.0)
    if not has_node:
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
        xls = collect_recent_xls(out)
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
