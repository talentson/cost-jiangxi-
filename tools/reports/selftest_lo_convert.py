# -*- coding: utf-8 -*-
"""LO 并发转换自测（0=通过 1=失败 2=用法错误）。

覆盖 2026-11-10 计价界面报的坑：本机已有 LibreOffice 实例（UNO 监听器）在跑时，
FODT→ODT/PDF 批处理转换会 rc=1 且 stderr 为空。判两件事：
  ① 空闲时：_convert 能出 odt + pdf；
  ② 被占用时：另一个 LoSession（kill_existing=False）占着 soffice 时，_convert
     仍能出件（每次尝试独立 profile），且失败时的异常必须带 rc/stdout/stderr。

用法：
  D:\\工作\\audit\\.venv\\Scripts\\python.exe tools\\reports\\selftest_lo_convert.py
"""

import importlib.util
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(WS, "tools", "engine"))
sys.path.insert(0, HERE)

_spec = importlib.util.spec_from_file_location(
    "lo_uno_conv", os.path.join(WS, "tools", "libreoffice", "lo_uno.py"))
lo_uno = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(lo_uno)

import audit_report_fodt as ARF  # noqa: E402

OK, BAD = [], []


def chk(name, cond, detail=""):
    (OK if cond else BAD).append(name)
    print("%-52s %s %s" % (name, "PASS" if cond else "FAIL", "" if cond else detail))


def _make_fodt(path):
    ARF.build_round_report  # noqa: B018  仅确认模块可用
    body = ("<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n"
            "<office:document xmlns:office=\"urn:oasis:names:tc:opendocument:"
            "xmlns:office:1.0\" xmlns:text=\"urn:oasis:names:tc:opendocument:"
            "xmlns:text:1.0\" office:version=\"1.3\" "
            "office:mimetype=\"application/vnd.oasis.opendocument.text\">"
            "<office:body><office:text><text:p>并发转换自测 LO_CONVERT_SELFTEST"
            "</text:p></office:text></office:body></office:document>")
    with open(path, "w", encoding="utf-8") as f:
        f.write(body)
    return path


def main():
    tmp = tempfile.mkdtemp(prefix="lo_conv_selftest_", dir=ARF._ensure(ARF.TEMP))
    fodt = _make_fodt(os.path.join(tmp, "自测文本.fodt"))
    outdir = os.path.join(tmp, "out")
    os.makedirs(outdir, exist_ok=True)

    # ① 空闲
    try:
        odt, pdf = ARF._convert(fodt, outdir)
        chk("① 空闲时 FODT→ODT", os.path.exists(odt) and os.path.getsize(odt) > 500,
            odt)
        chk("① 空闲时 FODT→PDF", os.path.exists(pdf) and os.path.getsize(pdf) > 500,
            pdf)
    except Exception as exc:
        chk("① 空闲时转换", False, str(exc)[:400])

    # ② 被占用：另起一个 LoSession 占住 soffice，再转一份
    prof = tempfile.mkdtemp(prefix="lo_take_", dir=ARF._ensure(ARF.TEMP))
    fodt2 = _make_fodt(os.path.join(tmp, "自测文本2.fodt"))
    try:
        with lo_uno.LoSession(log=os.path.join(ARF.TEMP, "soffice_convtest.log"),
                              profile=prof, kill_existing=False) as sess:
            chk("② 占用会话已起（desktop 可用）", sess.desktop is not None, "")
            try:
                odt2, pdf2 = ARF._convert(fodt2, outdir)
                chk("② 被占用时仍能出 ODT", os.path.exists(odt2), odt2)
                chk("② 被占用时仍能出 PDF", os.path.exists(pdf2), pdf2)
            except RuntimeError as exc:
                msg = str(exc)
                chk("② 被占用时不能出件→异常可诊断", all(
                    k in msg for k in ("rc=", "stderr=", "profile=", "cmd=")),
                    msg[:500])
    finally:
        # 收尾：先杀本会话进程树（含 soffice.bin）再删 profile，最后删本次临时目录
        ARF._reap_profile(prof)
        shutil.rmtree(prof, ignore_errors=True)
        chk("③ 占用会话的 profile 已删除", not os.path.exists(prof), prof)
        ARF._reap_profile(tmp)          # tmp 里没有进程了，只做带重试的删除
        chk("③ 自测临时目录已清理", not os.path.exists(tmp), tmp)
        # 只核「自己这两个 profile 的进程」没了；别人在跑的 soffice 不算失败
        toks = [os.path.basename(prof).lower(), os.path.basename(tmp).lower()]
        left = [(pid, cmd) for pid, cmd in ARF._list_soffice()
                if any(t in cmd.lower() for t in toks)]
        chk("③ 本次自测的 soffice 进程已回收", not left, str(left)[:300])

    print("LO_CONVERT_SELFTEST=%s pass=%d fail=%d"
          % ("PASS" if not BAD else "FAIL", len(OK), len(BAD)))
    return 0 if not BAD else 1


if __name__ == "__main__":
    sys.exit(main())
