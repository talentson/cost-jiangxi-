# -*- coding: utf-8 -*-
"""生成《竣工结算审核报告》ODT/PDF —— 不依赖 UNO Writer，直接写 FODT 再批处理转换。

（本机 headless Writer 的 close 会挂，已实测；FODT + soffice --convert-to 稳定可复现。）

对外只一个入口：
  build_round_report(out_dir, filename_base, title, meta_lines, basis_lines,
                     scope_text, conclusion_text, headers, table_rows, footer_lines)
返回 (fodt, odt, pdf)。
"""

import os
import re
import shutil
import subprocess
import tempfile
import time
import xml.sax.saxutils as su
from urllib.parse import unquote

SOFFICE = os.environ.get("JXJIA_SOFFICE") or r"C:\Program Files\LibreOffice\program\soffice.exe"
_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
# PROFILE 仅作历史口径保留；_convert 现在每次尝试都用独立临时 profile（并发不互锁）
PROFILE = os.environ.get("JXJIA_LO_PROFILE") or os.path.join(_ROOT, "_lo_batch")
TEMP = os.environ.get("JXJIA_TEMP") or os.path.join(_ROOT, "_tmp")

HEAD = """<?xml version="1.0" encoding="UTF-8"?>
<office:document xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0"
 xmlns:style="urn:oasis:names:tc:opendocument:xmlns:style:1.0"
 xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"
 xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0"
 xmlns:fo="urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0"
 office:version="1.3" office:mimetype="application/vnd.oasis.opendocument.text">
 <office:body><office:text>
"""
TAIL = """ </office:text></office:body>
</office:document>
"""


def _h(text, level=1):
    return '<text:h text:outline-level="%d">%s</text:h>\n' % (level, su.escape(text))


def _p(text):
    return "<text:p>%s</text:p>\n" % su.escape(str(text))


def _cell(text, bold=False):
    style = ' table:style-name="BoldCell"' if bold else ""
    return ('<table:table-cell office:value-type="string"%s><text:p>%s</text:p>'
            "</table:table-cell>" % (style, su.escape(str(text))))


def _table(rows, name="明细"):
    if not rows:
        return ""
    out = ['<table:table table:name="%s">' % name,
           '<table:table-column table:number-columns-repeated="%d"/>' % len(rows[0])]
    for i, r in enumerate(rows):
        out.append("<table:table-row>")
        for c in r:
            out.append(_cell(c, bold=(i == 0 or i == len(rows) - 1)))
        out.append("</table:table-row>")
    out.append("</table:table>\n")
    return "".join(out)


def _cover(cover):
    """封面：标题 + 字段 + 分页（soft-page-break，无需额外样式）。"""
    out = ["<text:p> </text:p>", "<text:p> </text:p>", "<text:p> </text:p>"]
    out.append("<text:p>%s</text:p>" % su.escape(cover.get("main", "审核报告")))
    out.append("<text:p> </text:p>")
    out.append("<text:p>%s</text:p>" % su.escape(cover.get("sub", "")))
    out += ["<text:p> </text:p>", "<text:p> </text:p>"]
    for line in cover.get("fields", []):
        out.append("<text:p>%s</text:p>" % su.escape(line))
    out += ["<text:p> </text:p>"]
    for line in cover.get("footer", []):
        out.append("<text:p>%s</text:p>" % su.escape(line))
    out.append("<text:p><text:soft-page-break/></text:p>")
    return out


def build_round_report(out_dir, filename_base, title, meta_lines, basis_lines,
                       scope_text, conclusion_text, headers, table_rows,
                       footer_lines=None, subtitle=None, cover=None):
    body = ([] if not cover else _cover(cover)) + [_h(title, 1),
            _p(subtitle if subtitle is not None
               else "（合成样例，非真实工程；本报告由 jxjia 引擎自动生成）")]
    for line in meta_lines:
        body.append(_p(line))
    body.append(_h("一、审核依据", 2))
    for s in basis_lines:
        body.append(_p("· " + s))
    body.append(_h("二、审核范围", 2))
    body.append(_p(scope_text))
    body.append(_h("三、审核结论", 2))
    body.append(_p(conclusion_text))
    body.append(_h("四、审减明细（与对比表同源）", 2))
    body.append(_table([headers] + table_rows, name="审减明细"))
    body.append(_h("五、签字页", 2))
    body.append(_p("审核人：____________　　复核人：____________"))
    body.append(_p("审核单位（盖章）：____________"))
    body.append(_p("日期：2026-11-08"))
    if footer_lines:
        for ln in footer_lines:
            body.append(_p(ln))

    os.makedirs(out_dir, exist_ok=True)
    fodt = os.path.join(out_dir, filename_base + ".fodt")
    with open(fodt, "w", encoding="utf-8") as f:
        f.write(HEAD + "".join(body) + TAIL)
    odt, pdf = _convert(fodt, out_dir)
    return fodt, odt, pdf


def _candidates():
    """soffice.exe 在有残留 soffice.bin 时会静默退出（exit 0 无输出）；
    soffice.com 是控制台版，可回退。两个都试，谁真的产出文件算谁。"""
    out = [SOFFICE]
    if SOFFICE.lower().endswith(".exe"):
        alt = SOFFICE[:-4] + ".com"
        if os.path.exists(alt):
            out.append(alt)
    return out


def _soffice_alive():
    """本机是否有 soffice 在跑（另一个 UNO 监听器/出件会话）。只看名称，不做清理。"""
    try:
        p = subprocess.run(["tasklist", "/FI", "IMAGENAME eq soffice.bin", "/NH"],
                           capture_output=True, timeout=20)
        return "soffice.bin" in p.stdout.decode("utf-8", "replace")
    except Exception:
        return False


def _convert_once(fodt, out_dir, profile):
    """一份 FODT → odt + pdf，用**独立 profile**（并发时各自一套，不与他实例互锁）。

    返回 (odt, pdf, diag)；任一格式失败抛 RuntimeError，消息里带
    returncode / 命令 / stdout / stderr 全文 / profile / 目标路径，
    不允许再出现「stderr 为空」的线上不可诊断异常。
    """
    url = "file:///" + profile.replace("\\", "/").replace(" ", "%20")
    base = os.path.splitext(os.path.basename(fodt))[0]
    odt = os.path.join(out_dir, base + ".odt")
    pdf = os.path.join(out_dir, base + ".pdf")
    env = os.environ.copy()
    env["TEMP"] = TEMP
    env["TMP"] = TEMP
    os.makedirs(TEMP, exist_ok=True)
    diag = []
    for fmt, target in (("odt", odt), ("pdf", pdf)):
        errs = []
        for exe in _candidates():
            try:
                os.remove(target)
            except OSError:
                pass
            cmd = [exe, "--headless", "--norestore", "--nologo",
                   "-env:UserInstallation=" + url,
                   "--convert-to", fmt, "--outdir", out_dir, fodt]
            p = subprocess.run(cmd, env=env, capture_output=True, timeout=240)
            so, se = (p.stdout or b"").decode("utf-8", "replace"), \
                     (p.stderr or b"").decode("utf-8", "replace")
            if p.returncode == 0 and os.path.exists(target):
                diag.append("%s rc=0 → %s" % (os.path.basename(exe), target))
                break
            errs.append(
                "exe=%s\n  rc=%s\n  cmd=%s\n  stdout=%s\n  stderr=%s\n  target=%s"
                % (os.path.basename(exe), p.returncode, " ".join(cmd),
                   so.strip()[-600:] or "（空）", se.strip()[-600:] or "（空）", target))
        else:
            busy = _soffice_alive()
            raise RuntimeError(
                "convert %s failed（fodt=%s）\nprofile=%s\nsoffice 在跑=%s\n%s\n"
                "提示：%s"
                % (fmt, fodt, profile, busy, "\n".join(errs),
                   "LibreOffice 正被其他实例占用（已有 soffice 进程）；"
                   "本函数已用独立 profile 重试过一次，请等对方出件结束再跑，"
                   "或先关掉那些实例。" if busy else
                   "本机没有其他 soffice，检查安装是否完好：%s" % SOFFICE))
    return odt, pdf, diag


def _url_to_path(url):
    """file:///D:/dsh/%E8%AE%A1... → D:\\dsh\\计价...（解码 + 规范大小写）。"""
    u = url.strip().strip('"')
    low = u.lower()
    if low.startswith("file:///"):
        u = u[8:]
    elif low.startswith("file://"):
        u = u[7:]
    u = unquote(u).replace("/", "\\")
    return os.path.normcase(os.path.normpath(u))


def _list_soffice():
    """返回 [(pid, 命令行)]；取不到就返回 []（不抛）。"""
    ps = ("Get-CimInstance Win32_Process -Filter \"Name='soffice.exe' or Name='soffice.bin'\""
          " | ForEach-Object { \"$($_.ProcessId)`t$($_.CommandLine)\" }")
    try:
        p = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                           capture_output=True, timeout=90)
    except Exception:
        return []
    out = []
    for line in p.stdout.decode("utf-8", "replace").splitlines():
        if "\t" not in line:
            continue
        pid, cmd = line.split("\t", 1)
        if pid.strip().isdigit():
            out.append((pid.strip(), cmd))
    return out


def _reap_profile(profile, tries=3):
    """结束仍在用**这一份 profile** 的 soffice，并把 profile 目录删干净。

    判据（硬）：命令行里 -env:UserInstallation 的 URL 解码后与 profile 绝对路径相等；
    兜底：路径不在命令行里（被转义/截断）时，按 profile 目录名子串再匹一次。
    命中后 taskkill /F /T（连 soffice.bin 子进程一起），再 rmtree 重试 3 次——
    Windows 上文件句柄释放有延迟，第一次删常报 0x5。
    不碰命令行里没有这份 profile 的实例。
    """
    prof_nc = os.path.normcase(os.path.normpath(profile))
    token = os.path.basename(profile.rstrip("\\/")).lower()
    killed = 0
    for pid, cmd in _list_soffice():
        hit = False
        m = re.search(r"-env:UserInstallation=(\S+)", cmd)
        if m:
            try:
                hit = _url_to_path(m.group(1)) == prof_nc
            except Exception:
                hit = False
        if not hit and token and token in cmd.lower():
            hit = True
        if hit:
            try:
                subprocess.run(["taskkill", "/F", "/T", "/PID", pid],
                               capture_output=True, timeout=30)
                killed += 1
            except Exception:
                pass
    if killed:
        time.sleep(1.0)
    for i in range(max(1, tries)):
        shutil.rmtree(profile, ignore_errors=True)
        if not os.path.exists(profile):
            break
        time.sleep(0.6)
    return killed


def _convert(fodt, out_dir, tries=2):
    """转换带重试：每次尝试换一个全新 profile（旧 profile 被占用/上锁时不复用）。"""
    last = None
    for i in range(max(1, tries)):
        profile = tempfile.mkdtemp(prefix="lo_conv_%d_" % i, dir=_ensure(TEMP))
        try:
            return _convert_once(fodt, out_dir, profile)[:2]
        except RuntimeError as exc:
            last = exc
            if i + 1 < max(1, tries):
                time.sleep(2)
        finally:
            _reap_profile(profile)      # 内含 rmtree（带重试）
    raise last


def _ensure(path):
    os.makedirs(path, exist_ok=True)
    return path
