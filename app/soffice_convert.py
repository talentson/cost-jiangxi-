# -*- coding: utf-8 -*-
"""LibreOffice headless 转换边界。

只做一件事：把 ``src`` 转成 ``fmt``，并显式区分「成功 / 失败 / 超时 / 缺件」。
用 ``soffice.com``（控制台版，会等待），每次独立 profile 与独立 TEMP/HOME，
避免受已运行实例、用户配置或沙箱写权限影响。
"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

DEFAULT_SOFFICE = r"C:\Program Files\LibreOffice\program\soffice.com"


class SofficeError(RuntimeError):
    """转换失败（含返回码、stderr、缺件、超时）。"""


class SofficeNotFound(SofficeError):
    """找不到 LibreOffice 可执行文件。"""


def find_soffice() -> str:
    """优先 SOFFICE_PATH，其次默认安装路径，最后 PATH。"""
    env = os.environ.get("SOFFICE_PATH")
    if env:
        return env
    if os.path.isfile(DEFAULT_SOFFICE):
        return DEFAULT_SOFFICE
    alt = shutil.which("soffice.com") or shutil.which("soffice")
    if alt:
        return alt
    raise SofficeNotFound(
        "未找到 LibreOffice：请设置 SOFFICE_PATH，或安装 LibreOffice（soffice.com）"
    )


def _child_env(profile: Path) -> dict[str, str]:
    """把子进程的 TEMP/HOME/APPDATA 全部收进独立目录。

    某些运行环境（CI/沙箱）只允许写工作区；LibreOffice 默认会写系统 TEMP/AppData，
    写不进去时会在 ``VCL ImplGetDefaultWindow`` 卡住。收进 profile 目录可避免。
    """
    dirs = {
        "TEMP": profile / "tmp",
        "TMP": profile / "tmp",
        "HOME": profile / "home",
        "USERPROFILE": profile / "home",
        "APPDATA": profile / "appdata",
        "LOCALAPPDATA": profile / "localappdata",
    }
    for path in dirs.values():
        path.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env.update({key: str(path) for key, path in dirs.items()})
    return env


def convert(src: str, fmt: str, outdir: str, timeout: int = 120) -> str:
    """把 ``src`` 转为 ``fmt``，返回产物绝对路径；失败抛 ``SofficeError``。"""
    binary = find_soffice()
    src_path = Path(src).resolve()
    out_dir = Path(outdir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    if not src_path.is_file():
        raise SofficeError(f"源文件不存在：{src_path}")

    profile = Path(tempfile.mkdtemp(prefix="lo_profile_"))
    try:
        env = _child_env(profile)
        cmd = [
            binary,
            "--headless",
            "--norestore",
            "--nologo",
            "--nodefault",
            "-env:UserInstallation=%s" % (profile / "profile").as_uri(),
            "--convert-to",
            fmt,
            "--outdir",
            str(out_dir),
            str(src_path),
        ]
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                env=env,
            )
        except subprocess.TimeoutExpired as exc:
            raise SofficeError(
                "LibreOffice 转换超时（%ss）：%s" % (timeout, src_path.name)
            ) from exc
        except OSError as exc:
            raise SofficeError("LibreOffice 无法启动：%s" % exc) from exc

        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout or "").strip()[-500:]
            raise SofficeError(
                "LibreOffice 转换失败（exit=%s）：%s" % (proc.returncode, detail)
            )

        out = out_dir / (src_path.stem + "." + fmt)
        if not out.is_file() or out.stat().st_size <= 0:
            listing = ""
            if out_dir.is_dir():
                listing = ", ".join(p.name for p in out_dir.iterdir())
            raise SofficeError(
                "LibreOffice 未产出目标产物：%s；目录内容：%s" % (out, listing)
            )
        return str(out)
    finally:
        shutil.rmtree(profile, ignore_errors=True)
