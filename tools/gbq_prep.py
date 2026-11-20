import sys, os, time# -*- coding: utf-8 -*-
"""把 GBQ4 带到「报表 → 批量导出到 Excel」这一步（供 gbq_pipeline / gbq_tick_export 使用）。

前置：GBQ4 已用 DETACHED 方式启动并打开了工程。
"""

sys.path.insert(0, r"D:/dsh/计价软件")
import importlib.util
spec = importlib.util.spec_from_file_location("g9", r"D:/dsh/计价软件/tools/gbq_export09.py")
g9 = importlib.util.module_from_spec(spec); spec.loader.exec_module(g9)
sys.path[:0] = [r"D:/dsh/计价软件/_pylibs2", r"D:/dsh/计价软件/_pylibs2/win32",
                r"D:/dsh/计价软件/_pylibs2/win32/lib"]
os.add_dll_directory(r"D:/dsh/计价软件/_pylibs2/pywin32_system32")
sys.stdout.reconfigure(encoding="utf-8")
import win32gui
ok = g9.handle_dialogs(time.time() + 150)
print("dialogs:", ok, "main:", bool(win32gui.FindWindow("TGBQ4MainForm", None)))
if not ok:
    # 再给一次机会：可能有延迟弹窗
    time.sleep(5)
    ok = g9.handle_dialogs(time.time() + 60)
    print("retry dialogs:", ok)
rep = g9.open_report()
print("report:", rep)
time.sleep(5)
if rep:
    g9.expand_report_nodes()
    time.sleep(2)
    names = [(d.window_text() or "").strip() for d in g9._uia_items(win32gui.FindWindow("TGBQ4JobReportBatchPreviewForm", None))]
    print("nodes:", [n for n in names if n in ("投标方", "招标控制价")][:3])
print("xl:", g9._open_excel_form())
