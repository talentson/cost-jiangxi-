# -*- coding: utf-8 -*-
"""LibreOffice 26.2 UNO 通用工具（启动 headless/invisible 实例、连接、关闭）。

实测环境（2026-11-07，本机）
  soffice : C:\\Program Files\\LibreOffice\\program\\soffice.exe   26.2.1.2（buildid 620）

本机实测结论（都踩过，已内化在代码里）
  1. **UNO 客户端必须用 LibreOffice 自带 Python**（program\\python.exe，核心 3.12.12）。
     用 D:\\工作\\audit\\.venv 的 3.12.15 虽然能 import uno、能 resolve，
     但第一次远程调用就抛 "Binary URP bridge disposed during call"（pyuno ABI 不匹配）。
     本模块 import 时若发现当前解释器不是自带的，会自动 re-exec 到自带 Python
     （子进程方式，透传 argv 与退出码；设 LO_REEXEC=1 可阻止再次切换）。
  2. 启动参数用 `--invisible`（服务端存活），`--headless` 在本机沙箱下常启动即退出。
  3. 首次用新 UserInstallation 建 profile 需 10~27 s，必须轮询 socket 等它监听，
     不要在端口刚开时立刻 resolve+调用（会断链）。
  4. 外部 Python 里 `from com.sun.star.xxx import Yyy` 多数不可用；
     只用 `from com.sun.star.beans import PropertyValue`，其余类型用
     uno.createUnoStruct("com.sun.star.lang.Locale") 或服务名字符串。
  5. 必须独立 UserInstallation，避免与用户手动打开的 LibreOffice 抢 profile。
  6. **批处理转换（--convert-to）不需要 UNO 也不受上述限制**，可作为导出兜底。
"""

import os
import socket
import subprocess
import sys
import time

LO_PROGRAM_DIR = os.environ.get(
    "LO_PROGRAM_DIR", r"C:\Program Files\LibreOffice\program")
SOFFICE = os.environ.get("LO_SOFFICE", os.path.join(LO_PROGRAM_DIR, "soffice.exe"))
BUNDLED_PYTHON = os.environ.get(
    "LO_BUNDLED_PYTHON", os.path.join(LO_PROGRAM_DIR, "python.exe"))

TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
WORKSPACE = os.path.dirname(os.path.dirname(TOOLS_DIR))  # D:\dsh\计价软件
PROFILE_DIR = os.path.join(WORKSPACE, "_lo_profile")
TEMP_DIR = os.path.join(WORKSPACE, "_tmp")


def _is_bundled_interpreter():
    exe = os.path.normcase(os.path.abspath(sys.executable))
    prog = os.path.normcase(os.path.abspath(LO_PROGRAM_DIR))
    return exe.startswith(prog)


def _reexec_bundled():
    """用 LibreOffice 自带 Python 重跑当前脚本（argv 原样透传）。"""
    if os.environ.get("LO_REEXEC") == "1" or _is_bundled_interpreter():
        return
    if not os.path.exists(BUNDLED_PYTHON):
        return
    env = os.environ.copy()
    env["LO_REEXEC"] = "1"
    sys.stderr.write("[lo_uno] 当前解释器 %s 非 LibreOffice 自带，切换为 %s\n"
                     % (sys.executable, BUNDLED_PYTHON))
    sys.stderr.flush()
    rc = subprocess.call([BUNDLED_PYTHON] + sys.argv, env=env)
    raise SystemExit(rc)


_reexec_bundled()

try:
    import uno
except ImportError:
    if LO_PROGRAM_DIR not in sys.path:
        sys.path.append(LO_PROGRAM_DIR)
    import uno

from com.sun.star.beans import PropertyValue  # noqa: E402


def prop(name, value):
    """构造 com.sun.star.beans.PropertyValue。"""
    p = PropertyValue()
    p.Name = name
    p.Value = value
    return p


def file_url(path):
    """本地路径 → file:/// URL（自动处理中文与空格）。"""
    return uno.systemPathToFileUrl(os.path.abspath(path))


def free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _port_open(port):
    s = socket.socket()
    s.settimeout(0.3)
    try:
        s.connect(("127.0.0.1", port))
        return True
    except Exception:
        return False
    finally:
        s.close()


def desktop_of(ctx):
    return ctx.ServiceManager.createInstanceWithContext(
        "com.sun.star.frame.Desktop", ctx)


def kill_soffice():
    """清掉残留 soffice 进程（本机实测：残留实例会让新实例启动即退出）。"""
    for name in ("soffice.bin", "soffice"):
        subprocess.call(["taskkill", "/F", "/IM", name + ".exe"],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class LoSession(object):
    """with LoSession() as sess:  sess.ctx / sess.desktop

    attempts>1 时，启动失败会清掉残留进程并用同一 profile 重试。

    kill_existing=False：进入时不清 soffice 进程（默认 True 保持既有脚本行为）。
    本机实测（2026-11-10）：多个出件脚本并发时，默认的 kill_soffice 会杀掉别的
    实例、批处理转换随之 rc=1；并发场景请传 kill_existing=False 并给每个会话
    一个独立 profile（profile=<唯一目录>），否则共用 profile 会互锁。
    """

    def __init__(self, port=None, connect_timeout=180.0, log=None,
                 profile=None, extra_args=(), attempts=2, mode="invisible",
                 kill_existing=None):
        self.port = port or free_port()
        self.connect_timeout = connect_timeout
        self.profile = profile or PROFILE_DIR
        self.extra_args = list(extra_args)
        self.attempts = attempts
        self.mode = mode
        self.log_path = log
        self.kill_existing = (
            os.environ.get("JXJIA_NO_KILL_SOFFICE") != "1"
            if kill_existing is None else kill_existing)
        self.proc = None
        self.ctx = None
        self.desktop = None
        self.startup_seconds = None

    def _env(self):
        os.makedirs(self.profile, exist_ok=True)
        os.makedirs(TEMP_DIR, exist_ok=True)
        env = os.environ.copy()
        env["TEMP"] = TEMP_DIR
        env["TMP"] = TEMP_DIR
        return env

    def _args(self):
        mode_flag = "--invisible" if self.mode == "invisible" else "--headless"
        return [
            SOFFICE,
            mode_flag,
            "--norestore",
            "--nologo",
            "-env:UserInstallation=" + file_url(self.profile),
            "--accept=socket,host=127.0.0.1,port=%d;urp;"
            "StarOffice.ComponentContext" % self.port,
        ] + self.extra_args

    def __enter__(self):
        # 残留实例会占住 profile（bridge 已 dispose 但进程不退），先清干净；
        # 并发场景（kill_existing=False）不清别人，改用独立 profile + 独立端口
        if self.kill_existing:
            kill_soffice()
            time.sleep(1.5)
        last = None
        for i in range(self.attempts):
            try:
                self._start_once()
                return self
            except Exception as exc:
                last = exc
                self._terminate()
                if i + 1 < self.attempts:
                    time.sleep(2)
                    if self.kill_existing:
                        kill_soffice()
                    time.sleep(2)
                    self.port = free_port()
        raise last

    def _start_once(self):
        t0 = time.time()
        out = subprocess.DEVNULL
        logf = None
        if self.log_path:
            os.makedirs(os.path.dirname(self.log_path), exist_ok=True)
            logf = open(self.log_path, "wb")
            out = logf
        try:
            self.proc = subprocess.Popen(self._args(), env=self._env(),
                                         stdout=out, stderr=logf or out)
            self.ctx = self._wait_bridge(t0)
            self.desktop = self._wait_desktop(t0)
        finally:
            if logf is not None:
                logf.close()
        self.startup_seconds = round(time.time() - t0, 2)

    def _log_tail(self):
        if not self.log_path or not os.path.exists(self.log_path):
            return ""
        data = open(self.log_path, "rb").read().decode("utf-8", "replace")
        return data[-1500:]

    def _fail(self, msg):
        return RuntimeError("%s（首次建 profile 需 10~27s）\nsoffice 输出尾部：\n%s"
                            % (msg, self._log_tail()))

    def _wait_bridge(self, t0):
        deadline = t0 + self.connect_timeout
        last = None
        while time.time() < deadline:
            if self.proc.poll() is not None:
                raise self._fail("soffice 启动即退出，exit=%s"
                                 % self.proc.returncode)
            if not _port_open(self.port):
                time.sleep(0.5)
                continue
            local = uno.getComponentContext()
            resolver = local.ServiceManager.createInstanceWithContext(
                "com.sun.star.bridge.UnoUrlResolver", local)
            try:
                return resolver.resolve(
                    "uno:socket,host=127.0.0.1,port=%d;urp;"
                    "StarOffice.ComponentContext" % self.port)
            except Exception as exc:  # 端口已开但服务未就绪
                last = exc
                time.sleep(1.0)
        raise self._fail("连接 soffice 超时 %.0fs（最后一次：%s）"
                         % (self.connect_timeout, last))

    def _wait_desktop(self, t0):
        deadline = t0 + self.connect_timeout
        last = None
        while time.time() < deadline:
            if self.proc.poll() is not None:
                raise self._fail("soffice 在调用 Desktop 前退出，exit=%s"
                                 % self.proc.returncode)
            try:
                return desktop_of(self.ctx)
            except Exception as exc:
                last = exc
                time.sleep(1.0)
        raise self._fail("创建 Desktop 服务超时：%s（若为 "
                         "'Binary URP bridge disposed'，检查是否用了非自带 Python）"
                         % last)

    def _terminate(self):
        pid = None
        try:
            if self.proc is not None:
                pid = self.proc.pid
        except Exception:
            pid = None
        try:
            if self.desktop is not None:
                self.desktop.terminate()
        except Exception:
            pass
        try:
            if self.proc is not None:
                self.proc.wait(timeout=30)
        except Exception:
            if self.proc is not None:
                self.proc.kill()
        # 兜底：soffice.exe 会拉起 soffice.bin 子进程，父进程退掉后子进程可能还在，
        # 于是「脚本早退了进程还活着」。只按本会话 pid 杀整棵树，不按进程名扫，
        # 不会误伤别人的实例。
        if pid:
            try:
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               timeout=30)
            except Exception:
                pass
        self.desktop = None

    def __exit__(self, *exc_info):
        self._terminate()
        # 兜底：bridge 断掉时 terminate() 调不到，soffice.bin 会留着占 profile。
        # kill_existing=False（并发场景）不杀他人的实例，只靠自己进程退出回收。
        if self.kill_existing:
            kill_soffice()
        return False
