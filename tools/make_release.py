# -*- coding: utf-8 -*-
r"""打包 MVP release/：可移植目录（相对路径）+ 示例工程 + 自测 + 文档。

结构：
  release\
    start_web.bat            相对路径（%~dp0），GBK+CRLF
    quickstart.md            快速上手
    使用说明.md               安装/操作/边界/目录/FAQ
    release_selftest.py      干净目录自测：启动 Web → 开示例工程 → 出 1 份 PDF
    tools\cli.py
    tools\engine\{calc_boq_poc,conv_selector,boq_xlsx}.py
    tools\libreoffice\lo_uno.py
    tools\reports\{gen_real_audit,audit_report_fodt}.py
    tools\web\{app.py, static\index.html}
    out\gld.sqlite            精简库：conv_norm_link_v2 / norm_item / material_swap_pool
    out\gld_子目索引.csv       精简列：series,book,id,code,name
    out\projects\real\白改黑-合盛路\project.db    示例工程
    out\projects\real\_样本导入登记.json
    out\std2024\单位继承_2013.csv
    out\2004真单价闭环\2004覆盖率_五专业.json

复现：python tools\\make_release.py
"""
import io
import os
import shutil
import sqlite3
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REL = os.path.join(ROOT, "release")
TEMP = os.environ.get("TEMP") or os.path.join(ROOT, "_tmp")

FILES = [
    ("tools\\cli.py", "tools\\cli.py"),
    ("tools\\engine\\calc_boq_poc.py", "tools\\engine\\calc_boq_poc.py"),
    ("tools\\engine\\conv_selector.py", "tools\\engine\\conv_selector.py"),
    ("tools\\engine\\boq_xlsx.py", "tools\\engine\\boq_xlsx.py"),
    ("tools\\engine\\sheet_registry.py", "tools\\engine\\sheet_registry.py"),
    ("tools\\engine\\direct_source.py", "tools\\engine\\direct_source.py"),
    ("tools\\engine\\discount_registry.py", "tools\\engine\\discount_registry.py"),
    ("tools\\interface\\p5_from_project.py", "tools\\interface\\p5_from_project.py"),
    ("tools\\interface\\p5_gen_v35.py", "tools\\interface\\p5_gen_v35.py"),
    ("tools\\interface\\p5_gen_minimal.py", "tools\\interface\\p5_gen_minimal.py"),
    ("out\\jx_interface\\xsd\\江西省清单计价文件交换标准V3.5__江西数据交换标准V3.5.xsd",
     "out\\jx_interface\\xsd\\江西省清单计价文件交换标准V3.5__江西数据交换标准V3.5.xsd"),
    ("tools\\libreoffice\\lo_uno.py", "tools\\libreoffice\\lo_uno.py"),
    ("tools\\reports\\gen_real_audit.py", "tools\\reports\\gen_real_audit.py"),
    ("tools\\reports\\audit_report_fodt.py", "tools\\reports\\audit_report_fodt.py"),
    ("tools\\reports\\gen_reports.py", "tools\\reports\\gen_reports.py"),
    ("tools\\reports\\gen_settle_reports.py", "tools\\reports\\gen_settle_reports.py"),
    ("tools\\reports\\caliber_profile.py", "tools\\reports\\caliber_profile.py"),
    ("tools\\reports\\gen_caliber_reports.py", "tools\\reports\\gen_caliber_reports.py"),
    ("tools\\reports\\verify_caliber.py", "tools\\reports\\verify_caliber.py"),
    ("tools\\web\\app.py", "tools\\web\\app.py"),
    ("tools\\web\\static\\index.html", "tools\\web\\static\\index.html"),
    ("tools\\web\\selftest_ui.py", "tools\\web\\selftest_ui.py"),
    ("tools\\web\\export_diag.py", "tools\\web\\export_diag.py"),
    ("quickstart.md", "quickstart.md"),
    ("out\\projects\\real\\白改黑-合盛路\\project.db",
     "out\\projects\\real\\白改黑-合盛路\\project.db"),
    ("out\\projects\\real\\_样本导入登记.json", "out\\projects\\real\\_样本导入登记.json"),
    ("out\\real\\下浮率登记.json", "out\\real\\下浮率登记.json"),
    ("out\\real\\v3_total_registry.json", "out\\real\\v3_total_registry.json"),
    ("out\\std2024\\单位继承_2013.csv", "out\\std2024\\单位继承_2013.csv"),
    ("out\\2004真单价闭环\\2004覆盖率_五专业.json",
     "out\\2004真单价闭环\\2004覆盖率_五专业.json"),
]
SLIM_TABLES = ["conv_norm_link_v2", "norm_item", "material_swap_pool"]

# 整目录随包（双口径模板：表头/措施项/声明全在模板里，缺了出不了件）
TREES = [
    ("tools\\reports\\template", "tools\\reports\\template"),
]


def build_slim_gld(dst):
    src = os.path.join(ROOT, "out", "gld.sqlite")
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if os.path.exists(dst):
        os.remove(dst)
    con = sqlite3.connect(dst)
    con.execute("attach database ? as src", (src,))
    for t in SLIM_TABLES:
        ddl = con.execute("select sql from src.sqlite_master where type='table' and name=?",
                          (t,)).fetchone()
        if not ddl:
            raise SystemExit("源库缺表：%s" % t)
        con.execute(ddl[0])
        con.execute("insert into main.\"%s\" select * from src.\"%s\"" % (t, t))
        n = con.execute("select count(*) from main.\"%s\"" % t).fetchone()[0]
        print("  slim %-20s %d 行" % (t, n))
    con.commit()
    con.execute("detach database src")
    con.close()
    return dst


def build_slim_index(dst):
    src = os.path.join(ROOT, "out", "gld_子目索引.csv")
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    n = 0
    with io.open(src, encoding="utf-8-sig") as f, io.open(dst, "w", encoding="utf-8-sig") as o:
        import csv
        rd = csv.DictReader(f)
        w = csv.writer(o)
        w.writerow(["series", "book", "id", "code", "name"])
        for r in rd:
            w.writerow([r["series"], r["book"], r["id"], r["code"], r["name"]])
            n += 1
    print("  slim 子目索引 %d 行" % n)
    return dst


def write_bat(dst):
    lines = [
        "@echo off",
        "chcp 936 >nul",
        "title 江西计价引擎 MVP - Web 最小界面（只读 + 点选）",
        "setlocal",
        "set \"HERE=%~dp0\"",
        "set \"HERE=%HERE:~0,-1%\"",
        "set PYTHONUTF8=1",
        "set PYTHONDONTWRITEBYTECODE=1",
        "set PYTHONIOENCODING=gbk:replace",
        "set JXJIA_WS=%HERE%",
        "set TEMP=%HERE%\\_tmp",
        "set TMP=%TEMP%",
        "if not exist \"%TEMP%\" mkdir \"%TEMP%\"",
        "if \"%JXJIA_PY%\"==\"\" set \"JXJIA_PY=D:\\工作\\audit\\.venv\\Scripts\\python.exe\"",
        "set PORT=8765",
        'if not "%~1"=="" set PORT=%~1',
        "",
        "taskkill /F /IM soffice.bin >nul 2>nul",
        'start "" powershell -NoProfile -WindowStyle Hidden -Command "Start-Sleep -Seconds 3; Start-Process \'http://127.0.0.1:%PORT%/\'"',
        "\"%JXJIA_PY%\" -m uvicorn app:app --app-dir \"%HERE%\\tools\\web\" --host 127.0.0.1 --port %PORT% --log-level warning",
        "",
        "echo.",
        "echo 服务已停止。按任意键关闭。",
        "pause >nul",
    ]
    io.open(dst, "w", encoding="gbk", newline="\r\n").write("\n".join(lines))
    print("  start_web.bat（相对路径，GBK+CRLF）")


def write_diag_bat(dst):
    """一键导出诊断包（不需服务在跑）：给用户反馈问题用。"""
    lines = [
        "@echo off",
        "chcp 936 >nul",
        "title 江西计价引擎 MVP - 导出诊断包",
        "setlocal",
        "set \"HERE=%~dp0\"",
        "set \"HERE=%HERE:~0,-1%\"",
        "set PYTHONUTF8=1",
        "set PYTHONDONTWRITEBYTECODE=1",
        "set PYTHONIOENCODING=gbk:replace",
        "set JXJIA_WS=%HERE%",
        "set TEMP=%HERE%\\_tmp",
        "set TMP=%TEMP%",
        "if not exist \"%TEMP%\" mkdir \"%TEMP%\"",
        "if \"%JXJIA_PY%\"==\"\" set \"JXJIA_PY=D:\\工作\\audit\\.venv\\Scripts\\python.exe\"",
        "\"%JXJIA_PY%\" \"%HERE%\\tools\\web\\export_diag.py\"",
        "",
        "echo.",
        "echo 诊断包在 %HERE%\\out\\diagnostics\\ 下（不含定额库/工程库原件）。按任意键关闭。",
        "pause >nul",
    ]
    io.open(dst, "w", encoding="gbk", newline="\r\n").write("\n".join(lines))
    print("  诊断包.bat（离线导出，GBK+CRLF）")


MANUAL = """# 使用说明（MVP · 江西 2013 清单 / 2004·2017 定额）

> 本地自用、开源。无需安装数据库；LibreOffice 26.2 只用于出 PDF/ODS。
> 本目录是**可整体拷贝**的绿色包：路径含中文/空格也能跑（`start_web.bat` 全部用 `%~dp0` 相对路径）。

## 1. 启动

双击 `start_web.bat`（或命令行 `start_web.bat 8766` 换端口）。它会：
1) 设 `JXJIA_WS` 指向本目录、`TEMP`=本目录 `_tmp`；
2) 清 soffice 残留；
3) 3 秒后自动打开 http://127.0.0.1:8765/ ；
4) 前台启动 uvicorn（关窗口即停）。

Python 默认用 `D:\\工作\\audit\\.venv\\Scripts\\python.exe`；换解释器：先 `set JXJIA_PY=<python.exe>` 再启动。
依赖：Python 3.12 + fastapi/uvicorn/openpyxl/pymupdf（venv 已装）；出 PDF 需 LibreOffice 26.2。

## 2. 示例工程

`out\\projects\\real\\白改黑-合盛路\\project.db`（真实工程，13 路之一）：
- v1 送审 11,778,046.15 / v2 审定 10,677,282.71 / v3 结算审核 9,699,371.21；
- 审减 59 行，分部分项审减 -1,039,364.28；
- 入口 B 直价**双值**：下浮前 10,263,884.88（computed 比例 8.26%、缺证清单 4 项）→ ×0.945 →
  下浮后 9,699,371.21（=表-04 总造价）。**2026-11-10 更正**：1.03005 = 1.09×0.945 是下浮 5.5%，
  不是模板混口径；6,607,803.49 是下浮额。下浮系数合同/招标依据未取得 → 状态「待核实（依据）」，
  界面/报告不得当「已核实」展示，也不得认定下浮合法/不当。

## 3. 界面（只读 + 点选 + P6.3 编辑）

- **工程**：左清单树 / 中子目·换算·人材机 / 右费用汇总；真实工程显示 v1/v2/v3 与审减原因分布；可切 2013/2024（2024 标「待核实」，不出审定件）。
- **定额换算**：输入定额编号 → 可用标准换算（直连 7,349/7,366）→ 点选预览（不落库）。
- **材料价**：族内排序、单价、`price_status`（有价 14,201/35,743=39.7%；无价标「待询价」）。
- **2024 单位（待核实）**：2013 同码继承 + OCR strict 候选，可用 3,286（78.2%），一律「待核实」不参与计算。
- **P6.3 编辑**：改组价 / 选换算 / 撤销 / 重放，全部写 `operation_log`（操作人可填）。
- **报表产物**：列出 `out\\reports\\` 下 ODS/PDF/ODT，点文件名浏览器内预览。
- **健康**：换算直连、材料价、项目数、报表数、LibreOffice、口径状态。

### 3.1 首屏引导（第一次打开就能动）

第一次打开自动弹「开始：先选一个工程」：① 打开示例工程（真实·合盛路）② 新建项目（2013 可用 / 2024 待核实；只建空工程，不代填清单与组价）③ 打开已有工程 ④ 看使用说明。
选过之后记在本机（localStorage），之后不再自动弹；页头「引导」按钮随时重开。

深链接（可直接贴给别人）：
`http://127.0.0.1:8765/?dir=<工程目录>&tab=health&welcome=0`
- `dir=` 指定工程目录；打不开时页面给可读提示并回退到列表第一个工程；
- `tab=` 直接跳到 `proj|quota|mat|rep|health|unit24|defects`；
- `welcome=0` 不弹引导（截图/演示用）。

### 3.2 错误提示（不吐 Python 栈）

接口报错统一返回 `{"ok":false,"error":{"code","message","hint","diag_id"}}`；页面右上角只显示**一行中文＋建议＋诊断编号**，
「复制诊断信息」复制的就是这套可读文本。真正的堆栈只写进 `out\\web_log\\err_<诊断编号>.log`，页面永不显示。
空状态（无清单/无报表/无材料命中）与加载态（重算中的进度条、"计算中…"）也已补齐，不会出现"点了没反应"。

### 3.3 诊断包（反馈问题一键带走）

页头「诊断包」按钮，或双击 `诊断包.bat`（服务没开也能导）：
- 产物 `out\\diagnostics\\诊断包_<时间戳>.zip`；
- 含 MANIFEST / env（python、workspace、关键路径）/ health / projects / onboarding / 最近 10 份错误日志 / 界面动作留痕；
- **不含** `gld.sqlite`、`project.db`、报表原件（体积大且涉原始数据）。

页面动作留痕写在 `out\\web_edit_audit.log`（新建工程、导出诊断包）；工程库只在「P6.3 编辑」里写 `operation_log`。

### 3.4 双口径出件（报表页下半屏）

「报表产物」页签下半屏列 `out\\reports\\caliber\\<口径>\\` 的 2013 / 2024 两套件，并显示同源 hash（`caliber_data.json` 的 `source_hash`，改一个数就对不上）。
2024 那栏固定标「不出审定件（待核实）· 金额待核实（不出金额）· 无独立规费」，页内红字提示不得把 2013 的审定/审减数搬过来。

出件命令（随包脚本，模板已带）：

```powershell
& $py '本目录\\tools\\reports\\gen_caliber_reports.py'   # → out\\reports\\caliber\\{2013,2024}\\ + caliber_data.json
& $py '本目录\\tools\\reports\\verify_caliber.py'        # 同源 hash 三处对齐 + 金额断言
```

改口径只改 `tools\\reports\\caliber_profile.py`（表头、措施项、声明都在里面），别去改表。

## 4. 出一条 PDF（命令行）

```powershell
$py='D:\\工作\\audit\\.venv\\Scripts\\python.exe'
& $py '本目录\\tools\\reports\\gen_real_audit.py' --dir '本目录\\out\\projects\\real\\白改黑-合盛路'
# → out\\reports\\real_audit\\合盛路\\审减对比表_合盛路.pdf / 竣工结算审核报告_合盛路.pdf
```

## 5. 自测（验收）

```powershell
& $py '本目录\\release_selftest.py'
# 期望末行 RELEASE_SELFTEST=PASS；它会把本目录拷到「中文 空格」临时目录再跑，验证路径不崩
# 默认 51 项；加 $env:JXJIA_RELEASE_CALIBER='1' 会再真跑一套 2013 双口径出件（54 项，慢几分钟）
```

### 5.1 两份清单与「白名单」（D-05，2026-11-11 定）

包里有两份清单，**分工不同、互不重叠、合起来覆盖全部随包文件**：

| 清单 | 覆盖什么 | 条数 |
|---|---|---|
| `SHA256SUMS.txt` | **代码与配置**：脚本、模板、入口 bat、文档、自测 | 51 |
| `DATA_SHA256SUMS.txt` | **数据底座**：`out\\gld.sqlite`、`gld_子目索引.csv`、合盛路 `project.db`、XSD、`下浮率登记.json`、`v3_total_registry.json`、`单位继承_2013.csv`、`2004覆盖率_五专业.json`、`_样本导入登记.json` | 9 |

- 每行格式：`sha256  字节数  相对路径`；大文件只记 sha 与字节数，不逐行校验；
- 两份清单在文件头都写明分工；**代码清单不含 `out\\`**，**数据清单全在 `out\\` 下**；
- **为什么要分开**：底座被替换，合盛路那套 10,263,884.88 → 9,699,371.21 就复现不出来，而代码清单核不出来。分开之后能分别判「代码漂移」和「底座漂移」。

**白名单（不进清单，属运行期产物）**：`out\\reports\\`、`out\\diagnostics\\`、`out\\web_log\\`、`out\\projects\\local\\`、`out\\web_edit_audit.log`、`_tmp\\`、`_lo_profile*\\`（LibreOffice 用户配置）、`_lo_batch\\`。除此之外**多一个文件都算不符**。

**独立核验**（不需要自测脚本，单独发人也行）：

```powershell
& $py '本目录\\verify_package.py'
# VERIFY_PACKAGE=PASS code=51 data=9   退出码 0=PASS / 1=有不符 / 2=清单缺失或格式错
```

它按四条判：① 两份清单各自只覆盖声明范围；② 互不重叠；③ 引用不遗漏（白名单外每个文件必须在某一份里）；④ sha 与字节数一致、引用的文件都在包里。

### 5.2 控制台中文（2026-11-11 修）

`start_web.bat` / `诊断包.bat` 都设了 `PYTHONDONTWRITEBYTECODE=1`（包里不留 `__pycache__`）与 `PYTHONIOENCODING=gbk:replace`——cmd 窗口是 cp936，Python 若按 UTF-8 输出会整屏乱码；`:replace` 保证个别 GBK 没有的符号变成 `?` 而不是抛 `UnicodeEncodeError` 中断脚本。行尾是单一 CRLF（早先写成 CRCRLF，cmd 里每行之间会多一个空行）。

## 6. 边界（硬约束）

1. **2024 口径一律「待核实」**，单位/规则不得用于计算，不出审定件；
2. **2017 单价「源自源表·未复算」**（SRC_COPIED），REAL 仅限 2004（基价=Σ消耗量×单价复算通过），两者不混列；
3. 无价材料「待询价」不进合计；不得写 0 冒充有价；
4. `out\\gld.sqlite` 只读（精简库仅含换算/子目/材料三表）；派生数据另建库；
5. 组价缺消耗量时单价列标「待消耗量/PENDING」，不编价。

## 7. 目录

```
release\\
  start_web.bat          启动（相对路径，设 PYTHONDONTWRITEBYTECODE=1，包里不留 __pycache__）
  诊断包.bat              一键导出诊断包（离线，不需要服务在跑）
  SHA256SUMS.txt         代码与配置清单（sha256 + 字节数 + 相对路径，不含 out\）
  DATA_SHA256SUMS.txt    数据底座清单（底座/索引/示例工程/登记/标准件，大文件只记 sha+字节数）
  quickstart.md          快速上手
  使用说明.md             本文件
  release_selftest.py    验收自测
  verify_package.py      随包完整性核验（两份清单四条判据，可单独发人）
  tools\\                 引擎/CLI/报表/Web（可移植）
  tools\\web\\export_diag.py   诊断包实现
  tools\\web\\selftest_ui.py   界面自测（首屏/错误/诊断包/新建项目/双口径面板）
  tools\\reports\\caliber_profile.py      双口径表头/措施/声明（唯一开关）
  tools\\reports\\gen_caliber_reports.py  双口径出件
  tools\\reports\\verify_caliber.py       同源 hash + 金额断言自检
  tools\\reports\\template\\caliber\\      双口径模板 18 份 + _index.json
  out\\gld.sqlite         精简数据底座（换算/子目/材料）
  out\\gld_子目索引.csv    子目索引（精简列）
  out\\projects\\real\\白改黑-合盛路\\project.db  示例工程
  out\\reports\\          报表产物（自测后生成）
  out\\diagnostics\\      诊断包（点「诊断包」后生成）
```
"""


def write_manual(dst):
    io.open(dst, "w", encoding="utf-8").write(MANUAL)
    print("  使用说明.md")


SELFTEST = r'''# -*- coding: utf-8 -*-
r"""release 验收自测：干净目录（中文+空格）→ 启动 Web → 开示例工程 → 出 1 份 PDF。

用法：& 'D:\工作\audit\.venv\Scripts\python.exe' <release>\release_selftest.py
退出码 0 = PASS。
"""
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
OK, BAD, SKIPPED = [], [], []


def chk(name, cond, detail=""):
    (OK if cond else BAD).append(name)
    print("%-46s %s %s" % (name, "PASS" if cond else "FAIL", "" if cond else detail))


def skip(name, why, kind="unknown"):
    """判不了就 SKIP：unknown → 终态 INCOMPLETE/exit 3；na（本场景不适用）→ PASS_WITH_SKIP_NA/exit 0。"""
    SKIPPED.append((name, why, kind))
    print("%-46s %s %s" % (name, "SKIP-" + kind.upper(), why))


def get(url, timeout=10):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def raw(url, timeout=20):
    """返回 (status, text)，4xx/5xx 不抛。"""
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def post(url, obj, timeout=30):
    data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST",
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def main():
    base = os.environ.get("TEMP") or tempfile.gettempdir()
    os.makedirs(base, exist_ok=True)
    # 干净目录：中文 + 空格（验证路径不崩）
    work = tempfile.mkdtemp(prefix="MVP 验收 ", dir=base)
    dst = os.path.join(work, "计价 MVP")
    shutil.copytree(HERE, dst)
    print("COPY ->", dst)
    os.environ["JXJIA_WS"] = dst
    os.environ["JXJIA_TEMP"] = os.path.join(dst, "_tmp")
    os.makedirs(os.environ["JXJIA_TEMP"], exist_ok=True)

    example = os.path.join(dst, "out", "projects", "real", "白改黑-合盛路", "project.db")
    chk("示例工程随包（合盛路 project.db）", os.path.exists(example))
    chk("精简数据底座存在", os.path.exists(os.path.join(dst, "out", "gld.sqlite")))
    chk("子目索引随包", os.path.exists(os.path.join(dst, "out", "gld_子目索引.csv")))
    trel = os.path.join(dst, "tools", "reports")
    for fn in ("caliber_profile.py", "gen_caliber_reports.py", "verify_caliber.py",
               "gen_reports.py", "gen_settle_reports.py"):
        chk("双口径脚本随包：%s" % fn, os.path.exists(os.path.join(trel, fn)))
    tdir = os.path.join(trel, "template", "caliber")
    chk("双口径模板随包（template\\caliber >=18 份）",
        os.path.isdir(tdir) and len(os.listdir(tdir)) >= 18,
        str(len(os.listdir(tdir)) if os.path.isdir(tdir) else 0))

    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    log_path = os.path.join(work, "web.log")
    log = open(log_path, "w", encoding="utf-8")
    env = dict(os.environ)
    env["JXJIA_WS"] = dst
    env["PYTHONDONTWRITEBYTECODE"] = "1"   # 跑完不在包里留 __pycache__
    p = subprocess.Popen([PY, "-m", "uvicorn", "app:app", "--app-dir",
                          os.path.join(dst, "tools", "web"),
                          "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning"],
                         cwd=dst, stdout=log, stderr=log, env=env)
    base_url = "http://127.0.0.1:%d" % port
    up = False
    for _ in range(40):
        try:
            h = get(base_url + "/api/health", 3)
            up = h.get("ok") is True
            break
        except Exception:
            time.sleep(0.5)
    if not up:
        try:
            log.close()
            tail = io.open(log_path, encoding="utf-8", errors="replace").read()[-400:]
        except Exception:
            tail = ""
        chk("干净目录启动 Web（端口 %d）" % port, False, tail)
    else:
        chk("干净目录启动 Web（端口 %d）" % port, True)
    if up:
        pj = get(base_url + "/api/projects")
        real = [x for x in pj["rows"] if x.get("kind") == "real"]
        chk("项目列表含示例工程（真实）", any(x.get("road") == "合盛路" for x in real), str(len(real)))
        he = next((x for x in real if x.get("road") == "合盛路"), None)
        if he:
            d = urllib.request.quote(he["dir"])
            rp = get(base_url + "/api/project?regime=2013&dir=" + d)
            dr = rp.get("direct") or {}
            chk("示例工程直价下浮前 10,263,884.88 → 下浮后 9,699,371.21",
                dr.get("total") == "9699371.21"
                and str(dr.get("下浮前总造价")) == "10263884.88"
                and str(dr.get("下浮率")) == "0.945",
                "%s/%s/%s" % (dr.get("total"), dr.get("下浮前总造价"), dr.get("下浮率")))
            chk("示例工程总造价状态=待核实（下浮依据）",
                "待核实" in (dr.get("总造价状态") or "")
                and "下浮" in (dr.get("总造价状态") or ""), str(dr.get("总造价状态")))
            chk("下浮 0.945 已应用", str((dr.get("下浮") or {}).get("系数")) == "0.945",
                str(dr.get("下浮")))
            v = get(base_url + "/api/versions?dir=" + d)
            chk("版本 v1/v2/v3 + 审减 59 行",
                len(v["versions"]) == 3 and v["audit"]["rows"] == 59, str(len(v["versions"])))
        q = get(base_url + "/api/quota?code=9-14&series=" +
                urllib.request.quote("江西2001序列定额") + "&book=" + urllib.request.quote("房屋修缮"))
        chk("定额换算直连可用（9-14 → 1 条）", q.get("count") == 1, str(q.get("count")))
        u = get(base_url + "/api/unit2024?q=010101001")
        chk("2024 单位继承表可用", u.get("available") is True)
        chk("首页可达", urllib.request.urlopen(base_url + "/", timeout=10).status == 200)

        # ---- 首屏引导 / 可读错误 / 诊断包 / 新建项目（v0.2） ----
        onb = get(base_url + "/api/onboarding")
        chk("首屏引导：示例工程可用（真实）",
            (onb.get("example") or {}).get("available") is True
            and (onb.get("example") or {}).get("kind") == "real")
        chk("首屏引导：四条口径徽标（2024 待核实/2017 未复算/待询价）",
            len(onb.get("caliber_notes") or []) == 4
            and "待核实" in " ".join(onb.get("caliber_notes")))
        code, txt = raw(base_url + "/api/project?dir=" + urllib.request.quote("Z:\\无此工程"))
        chk("404 返回可读错误信封（code/message/hint）",
            code == 404 and '"ok":false' in txt.replace(" ", "")
            and '"hint"' in txt.replace(" ", ""), "%s %s" % (code, txt[:120]))
        chk("404 正文不含 Python 栈", "Traceback" not in txt and 'File "' not in txt)
        code, txt = raw(base_url + "/api/quota/search?q=")
        chk("422 参数错误中文化", code == 422 and "不能为空" in txt, "%s %s" % (code, txt[:120]))
        code, txt = raw(base_url + "/api/file?path=" + urllib.request.quote(
            os.path.join(dst, "tools", "cli.py")))
        chk("越权预览 403 可读", code == 403 and '"ok":false' in txt.replace(" ", ""))
        _, html = raw(base_url + "/")
        chk("首页含首屏引导层", 'id="welcome"' in html and "打开示例工程" in html)
        chk("首页含错误提示与诊断包入口",
            'id="errhost"' in html and 'id="btn-diag"' in html)
        code, txt = post(base_url + "/api/new_project",
                         {"name": "", "boq": "2013", "tax": "一般"})
        chk("新建项目：空名称被拒（可读）", code == 400 and "名称不能为空" in txt, txt[:120])
        code, txt = post(base_url + "/api/diag/export", {"page": "release-selftest"})
        dj = json.loads(txt) if txt.strip().startswith("{") else {}
        chk("诊断包可导出（HTTP）", code == 200 and dj.get("ok") is True
            and os.path.exists(dj.get("path") or ""), txt[:120])
    p.terminate()
    try:
        p.wait(timeout=10)
    except Exception:
        p.kill()
    log.close()

    # 出 1 份 PDF（FODT + LibreOffice 批处理）
    r = subprocess.run([PY, os.path.join(dst, "tools", "reports", "gen_real_audit.py"),
                        "--dir", os.path.join(dst, "out", "projects", "real", "白改黑-合盛路")],
                       capture_output=True, timeout=600, env=env)
    out = (r.stdout or b"").decode("utf-8", "replace") + (r.stderr or b"").decode("utf-8", "replace")
    chk("生成真实审核报告 rc=0", r.returncode == 0, out[-300:])
    pdir = os.path.join(dst, "out", "reports", "real_audit", "合盛路")
    pdfs = [f for f in os.listdir(pdir)] if os.path.isdir(pdir) else []
    pdf = [f for f in pdfs if f.endswith(".pdf")]
    chk("产出 PDF（>=1 份）", bool(pdf), str(pdfs[:5]))
    if pdf:
        path = os.path.join(pdir, pdf[0])
        size = os.path.getsize(path)
        chk("PDF 非空（>10KB）", size > 10000, str(size))
        try:
            import pymupdf

            doc = pymupdf.open(path)
            chk("PDF 页数 >=1 且含标题", doc.page_count >= 1 and
                "合盛路" in doc[0].get_text(), "%s 页" % doc.page_count)
            doc.close()
        except Exception as e:
            skip("PDF 可打开（pymupdf）", "pymupdf 不可用：%s" % e)

    # 离线诊断包（Web 已停也能导；给用户反馈问题用）
    r = subprocess.run([PY, os.path.join(dst, "tools", "web", "export_diag.py")],
                       capture_output=True, timeout=180, env=env)
    out2 = (r.stdout or b"").decode("utf-8", "replace") + \
        (r.stderr or b"").decode("utf-8", "replace")
    chk("离线诊断包 export_diag.py rc=0", r.returncode == 0, out2[-200:])
    ddir = os.path.join(dst, "out", "diagnostics")
    zips = sorted(f for f in os.listdir(ddir)) if os.path.isdir(ddir) else []
    chk("诊断包 zip 生成（>=1 份）", bool(zips), str(zips))
    if zips:
        import zipfile
        with zipfile.ZipFile(os.path.join(ddir, zips[-1])) as z:
            names = z.namelist()
        chk("诊断包含 manifest/env/health",
            all(k in names for k in ("MANIFEST.txt", "env.txt", "health.json")), str(names))
        chk("诊断包不带工程库/定额库",
            not [n for n in names if n.endswith((".db", ".sqlite"))], str(names))
    chk("诊断包.bat 随包", os.path.exists(os.path.join(dst, "诊断包.bat")))

    # 双口径：导入体检（快）＋ 可选真跑一套（JXJIA_RELEASE_CALIBER=1）
    smoke = ("import sys,os;sys.path[:0]=[os.path.join(%r,'tools','reports')];"
             "import caliber_profile as CP, verify_caliber;"
             "print('CALIBER_IMPORT_OK',CP.CALIBERS['2013']['issue_level'],"
             "CP.CALIBERS['2024']['issue_level'])" % dst)
    r = subprocess.run([PY, "-c", smoke], capture_output=True, timeout=180, env=env, cwd=dst)
    o3 = (r.stdout or b"").decode("utf-8", "replace") + (r.stderr or b"").decode("utf-8", "replace")
    chk("双口径脚本可导入（2013 可出件 / 2024 不出审定件）",
        r.returncode == 0 and "CALIBER_IMPORT_OK" in o3 and "不出审定件" in o3, o3[-200:])
    if os.environ.get("JXJIA_RELEASE_CALIBER") == "1":
        r = subprocess.run([PY, os.path.join(dst, "tools", "reports",
                                            "gen_caliber_reports.py"), "--only", "2013"],
                           capture_output=True, timeout=2400, env=env, cwd=dst)
        o4 = (r.stdout or b"").decode("utf-8", "replace") + (r.stderr or b"").decode("utf-8", "replace")
        chk("双口径真实出件（--only 2013）rc=0", r.returncode == 0, o4[-400:])
        cdir = os.path.join(dst, "out", "reports", "caliber", "2013")
        cpdf = sorted(f for f in os.listdir(cdir) if f.endswith(".pdf")) if os.path.isdir(cdir) else []
        chk("2013 口径出件 >=9 份 PDF（9 表 + 首审/复审文书）", len(cpdf) >= 9, str(len(cpdf)))
        cjson = os.path.join(dst, "out", "reports", "caliber", "caliber_data.json")
        chk("caliber_data.json 落盘（含 source_hash）",
            os.path.exists(cjson) and '"source_hash"' in io.open(cjson, encoding="utf-8").read()[:4000],
            cjson)

    # 包内不留字节码（跑完全部子进程后再查，等于复现用户双击一次的现场）
    pyc = [os.path.join(r, f) for r, _, fs in os.walk(dst) for f in fs
           if f.endswith((".pyc", ".pyo"))]
    pyd = [os.path.join(r, d) for r, ds, _ in os.walk(dst) for d in ds if d == "__pycache__"]
    chk("包内无字节码（__pycache__ 0 / *.pyc 0）", not pyc and not pyd,
        "pyc=%d pycache=%d %s" % (len(pyc), len(pyd), (pyc + pyd)[:3]))
    try:
        bat = io.open(os.path.join(dst, "start_web.bat"), encoding="gbk").read()
    except Exception:
        bat = ""
    chk("start_web.bat 设 PYTHONDONTWRITEBYTECODE=1", "PYTHONDONTWRITEBYTECODE=1" in bat)
    # 控制台契约：cmd 是 cp936，Python 若按 UTF-8 输出就会乱码；行尾若写成 CRCRLF 会多出空行
    for bn in ("start_web.bat", "诊断包.bat"):
        bp = os.path.join(dst, bn)
        rb = open(bp, "rb").read() if os.path.exists(bp) else b""
        txt = rb.decode("gbk", "replace")
        chk("%s 设 PYTHONIOENCODING=gbk（cmd 不乱码）" % bn, "PYTHONIOENCODING=gbk" in txt)
        chk("%s 行尾单一 CRLF（无 CRCRLF）" % bn, rb.count(b"\r\r\n") == 0)
    # 两份清单：代码/配置（SHA256SUMS）+ 数据底座（DATA_SHA256SUMS），互不重叠、合起来不遗漏
    man = os.path.join(dst, "SHA256SUMS.txt")
    dman = os.path.join(dst, "DATA_SHA256SUMS.txt")
    chk("代码清单 SHA256SUMS.txt 随包", os.path.exists(man))
    chk("数据清单 DATA_SHA256SUMS.txt 随包", os.path.exists(dman))

    def _parse(p):
        rows, badfmt = [], 0
        for line in io.open(p, encoding="utf-8").read().splitlines():
            if not line or line.startswith("#"):
                continue
            parts = line.split(None, 2)
            if len(parts) != 3 or len(parts[0]) != 64:
                badfmt += 1
                continue
            rows.append((parts[2], parts[0], int(parts[1])))
        return rows, badfmt

    if os.path.exists(man) and os.path.exists(dman):
        import hashlib
        code_rows, f1 = _parse(man)
        data_rows, f2 = _parse(dman)
        chk("两份清单格式正常（sha 字节 路径）", f1 == 0 and f2 == 0, "bad=%d/%d" % (f1, f2))
        chk("代码清单不含 out\\（分工声明）",
            not [r for r, _h, _n in code_rows if r.startswith("out/")])
        chk("数据清单全在 out\\ 下且 >=9 件",
            bool(data_rows) and all(r.startswith("out/") for r, _h, _n in data_rows)
            and len(data_rows) >= 9, str(len(data_rows)))
        dpaths = [r for r, _h, _n in data_rows]
        chk("数据清单含精简底座与合盛路示例工程",
            any(r.endswith("out/gld.sqlite") for r in dpaths)
            and any("白改黑-合盛路/project.db" in r for r in dpaths), str(dpaths[:3]))
        inter = set(r for r, _h, _n in code_rows) & set(dpaths)
        chk("两份清单互不重叠", not inter, str(sorted(inter)[:3]))
        RT = ("out/reports/", "out/diagnostics/", "out/web_log/",
              "out/projects/local/", "out/web_edit_audit.log")
        listed = set(r for r, _h, _n in code_rows) | set(dpaths)
        unlisted = []
        for root, _dirs, fs in os.walk(dst):
            for fn in fs:
                p = os.path.join(root, fn)
                rel = os.path.relpath(p, dst).replace("\\", "/")
                if rel in ("SHA256SUMS.txt", "DATA_SHA256SUMS.txt"):
                    continue
                seg = rel.split("/")[0]
                # 运行期产物：_tmp、LibreOffice profile（_lo_profile*）、_lo_batch、out 下生成物
                if seg in ("_tmp", "_lo_batch") or seg.startswith("_lo_profile"):
                    continue
                if rel.endswith((".pyc", ".pyo")) or rel.startswith(RT):
                    continue
                if rel not in listed:
                    unlisted.append(rel)
        chk("不遗漏：清单外只剩运行期产物", not unlisted, str(unlisted[:5]))
        miss, bad = [], []
        for rel, h, _n in code_rows + data_rows:
            p = os.path.join(dst, rel.replace("/", os.sep))
            if not os.path.exists(p):
                miss.append(rel)
            elif hashlib.sha256(open(p, "rb").read()).hexdigest() != h:
                bad.append(rel)
        chk("两份清单引用的文件都在包里", not miss, str(miss[:3]))
        chk("两份清单 sha 与实物一致（未漂移）", not bad, str(bad[:3]))
        head = io.open(man, encoding="utf-8").read()[:800]
        chk("代码清单头写明与数据清单的分工", "DATA_SHA256SUMS.txt" in head)

    # 独立核验脚本：跑过界面/出件/双清单之后再跑一次，必须仍 PASS
    vp = os.path.join(dst, "verify_package.py")
    chk("verify_package.py 随包", os.path.exists(vp))
    if os.path.exists(vp):
        r = subprocess.run([PY, vp], capture_output=True, timeout=600, env=env, cwd=dst)
        o5 = (r.stdout or b"").decode("utf-8", "replace") + (r.stderr or b"").decode("utf-8", "replace")
        chk("verify_package.py 自跑 PASS（全部子进程跑完之后）",
            r.returncode == 0 and "VERIFY_PACKAGE=PASS" in o5, o5[-300:])
        body = io.open(vp, encoding="utf-8").read()
        chk("核验脚本声明白名单口径", "_lo_profile" in body and "out/reports/" in body)

    # D-06：发布包必须带「入口判据 n_ref>0 一律直价」的修复，且包内 cli.py 真能跑通
    clip = os.path.join(dst, "tools", "cli.py")
    csrc = io.open(clip, encoding="utf-8").read() if os.path.exists(clip) else ""
    chk("包内 cli.py 含入口判据（direct 或 auto 且 n_ref>0）",
        'mode == "direct" or (mode == "auto" and n_ref > 0)' in csrc)
    fproj = os.path.join(dst, "out", "projects", "real", "白改黑-合盛路")
    r = subprocess.run([PY, clip, "fee", "--dir", fproj, "--mode", "auto"],
                       capture_output=True, timeout=900, env=env, cwd=dst)
    o6 = (r.stdout or b"").decode("utf-8", "replace") + (r.stderr or b"").decode("utf-8", "replace")
    chk("包内 fee --mode auto 走直价且 total=9699371.21（D-06 随包）",
        r.returncode == 0 and "FEE_MODE=direct(auto" in o6 and "total=9699371.21" in o6,
        o6[-300:])

    # 开发期工具不进包（FILES 是白名单；这里把「有人把自测脚本登记进来」变成红灯）
    dev_tools = ("selftest_fee_mode_dispatch.py", "selftest_quota_miss.py",
                 "check_price_coverage_caliber.py", "qa_run.py", "qa_independent.py")
    found = [fn for fn in dev_tools
             if any(f == fn for _r, _d, fs in os.walk(dst) for f in fs)]
    chk("开发期自测工具不进包（%d 个抽查）" % len(dev_tools), not found, str(found))

    # 作废口径残留（Chief 2026-11-13）：对外件里不得把旧值当「当前值」挂着。
    # 判据与 Chief 的扫描器一致：归档/保护性表述、新旧并列放行；其余命中即残留。
    # 三条已踩过的坑：不扫自己上次的输出（本包内无扫描 JSON，另按文件名排除）、
    # 同一行同时含旧值与现行值（新旧并列）放行、不因「作废」二字而无差别放行整文件。
    # 自引用坑：判据自己的字面量不能出现在被扫文件里，故拆开拼接
    bad_tokens = ("13" + "/74", "17" + ".6%", "124," + "785.20")
    ok_tokens = ("9/74", "12.162", "作废", "撤回", "撤前", "错归因", "必须为 0", "已清除")
    hits, forgiven = [], 0
    for root, dirs, fs in os.walk(dst):
        dirs[:] = [d for d in dirs if d not in ("_tmp", "__pycache__")
                   and not d.startswith("_lo_profile")]
        for fn in fs:
            if fn.lower().endswith((".pyc", ".pyo", ".db", ".sqlite", ".zip",
                                    ".png", ".pdf", ".ods", ".odt", ".fodt", ".xlsx")):
                continue
            if "作废值扫描" in fn or "deprecated_scan" in fn:
                continue          # 自引用：不扫扫描器上一次的输出
            if fn in ("release_selftest.py", "verify_package.py"):
                continue          # 判据自身：它的代码里必然出现判据字面量（已拆拼），不是对外件
            if fn.startswith(("selftest_", "test_")):
                continue          # 测试夹具：刻意写旧值做断言，不算对外件
            p = os.path.join(root, fn)
            try:
                txt = io.open(p, encoding="utf-8", errors="ignore").read()
            except Exception:
                continue
            for i, line in enumerate(txt.splitlines(), 1):
                found = [t for t in bad_tokens if t in line]
                if not found:
                    continue
                # 命中率巧合：该 token 只在同行出现 74 时才判旧口径
                # （滨江西路本表命中率恰好是 9/51，数值巧合但与撤前口径无关）
                found = [t for t in found if not (t.endswith(".6%") and "74" not in line)]
                if not found:
                    continue
                if any(k in line for k in ok_tokens):
                    forgiven += 1
                    continue
                hits.append("%s:%d" % (os.path.relpath(p, dst), i))
    chk("包内作废口径残留 0（保护性表述/新旧并列放行 %d 行）" % forgiven, not hits,
        str(hits[:5]))

    print("")
    _unk = [s for s in SKIPPED if s[2] == "unknown"]
    _na = [s for s in SKIPPED if s[2] == "na"]
    if BAD:
        status, rc = "FAIL", 1
    elif _unk:
        status, rc = "INCOMPLETE", 3     # 有判不了的：不知道就不许 exit 0
    elif _na:
        status, rc = "PASS_WITH_SKIP_NA", 0
    else:
        status, rc = "PASS", 0
    print("RELEASE_SELFTEST=%s pass=%d fail=%d skip=%d（na %d / unknown %d）"
          % (status, len(OK), len(BAD), len(SKIPPED), len(_na), len(_unk)))
    if BAD:
        print("FAILED: " + ", ".join(BAD))
    if SKIPPED:
        print("SKIPPED（未验）:")
        for _n, _w, _k in SKIPPED:
            print("  - [%s] %s —— %s" % (_k, _n, _w))
    if BAD:
        print("工作目录保留：" + work)
    else:
        shutil.rmtree(work, ignore_errors=True)
    return rc


if __name__ == "__main__":
    sys.exit(main())
'''


RUNTIME_DIRS = ("reports", "diagnostics", "web_log", os.path.join("projects", "local"))


def _sha_rows(dst, skip_root_out=False, only_out=False):
    """收集 (相对路径, sha256, 字节数)。两份清单共用，口径只在这里分。"""
    import hashlib
    rows = []
    for root, dirs, fs in os.walk(dst):
        rel_root = os.path.relpath(root, dst)
        parts = [] if rel_root == "." else rel_root.split(os.sep)
        dirs[:] = [d for d in dirs if d not in ("_tmp", "__pycache__")]
        in_out = bool(parts) and parts[0] == "out"
        if skip_root_out and in_out:
            continue
        if only_out and not in_out:
            continue
        if in_out and len(parts) > 1 and parts[1] in RUNTIME_DIRS:
            continue
        for fn in fs:
            if fn in ("SHA256SUMS.txt", "DATA_SHA256SUMS.txt") or fn.endswith((".pyc", ".pyo")):
                continue
            p = os.path.join(root, fn)
            rel = os.path.relpath(p, dst).replace("\\", "/")
            h = hashlib.sha256(open(p, "rb").read()).hexdigest()
            rows.append((rel, h, os.path.getsize(p)))
    rows.sort()
    return rows


def _write_sums(path, head, rows):
    io.open(path, "w", encoding="utf-8", newline="\n").write(
        "\n".join(head + ["%s  %10d  %s" % (h, n, r) for r, h, n in rows]) + "\n")
    print("  %s（%d 个文件）" % (os.path.basename(path), len(rows)))
    return len(rows)


VERIFY_PKG = r'''# -*- coding: utf-8 -*-
r"""随包完整性核验（不依赖 release_selftest.py，可单独发给任何人跑）。

用法：python verify_package.py [--quiet]
判据四条：
  1) 两份清单各自只覆盖声明范围：SHA256SUMS.txt 不含 out\；DATA_SHA256SUMS.txt 全在 out\ 下；
  2) 互不重叠：同一路径不得同时出现在两份清单里；
  3) 引用不遗漏：白名单（运行期产物）以外，包内每个文件必须落在某一份清单里；
  4) sha 与实物一致、字节数一致，清单引用的文件都在包里。
退出码：0=PASS，1=有不符，2=清单缺失/格式错。
"""
import hashlib
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CODE_MAN = "SHA256SUMS.txt"
DATA_MAN = "DATA_SHA256SUMS.txt"
SELF = "verify_package.py"

# 运行期产物：跑过界面/出件/自测后才出现，不属于随包内容
RUNTIME_SEG = ("_tmp", "_lo_batch")
RUNTIME_SEG_PREFIX = ("_lo_profile",)
RUNTIME_OUT = ("out/reports/", "out/diagnostics/", "out/web_log/",
               "out/projects/local/", "out/web_edit_audit.log")


def parse(path):
    rows, bad = {}, []
    for i, line in enumerate(io.open(path, encoding="utf-8").read().splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        parts = line.split(None, 2)
        if len(parts) != 3 or len(parts[0]) != 64 or not parts[1].isdigit():
            bad.append("第 %d 行格式不对：%s" % (i, line[:80]))
            continue
        rows[parts[2]] = (parts[0], int(parts[1]))
    return rows, bad


def is_runtime(rel):
    seg = rel.split("/")[0]
    if seg in RUNTIME_SEG or seg.startswith(RUNTIME_SEG_PREFIX):
        return True
    return rel.startswith(RUNTIME_OUT)


def main(argv):
    quiet = "--quiet" in argv
    for p in (CODE_MAN, DATA_MAN):
        if not os.path.exists(os.path.join(HERE, p)):
            print("MISSING %s（这份包没带清单，无法核验）" % p)
            return 2
    code, bad1 = parse(os.path.join(HERE, CODE_MAN))
    data, bad2 = parse(os.path.join(HERE, DATA_MAN))
    if bad1 or bad2:
        for e in (bad1 + bad2)[:10]:
            print("FORMAT " + e)
        print("VERIFY_PACKAGE=FAIL format")
        return 2

    fails = []
    leak = [r for r in code if r.startswith("out/")]
    if leak:
        fails.append("代码清单混入 out\\：%s" % leak[:3])
    outof = [r for r in data if not r.startswith("out/")]
    if outof:
        fails.append("数据清单含 out\\ 外路径：%s" % outof[:3])
    if len(data) < 9:
        fails.append("数据清单只有 %d 条（应 >=9）" % len(data))
    inter = set(code) & set(data)
    if inter:
        fails.append("两份清单重叠：%s" % sorted(inter)[:3])

    listed = set(code) | set(data)
    unlisted, missing = [], []
    for root, _dirs, fs in os.walk(HERE):
        for fn in fs:
            rel = os.path.relpath(os.path.join(root, fn), HERE).replace("\\", "/")
            if rel in (CODE_MAN, DATA_MAN, SELF):
                continue
            if rel.endswith((".pyc", ".pyo")) or is_runtime(rel):
                continue
            if rel not in listed:
                unlisted.append(rel)
    if unlisted:
        fails.append("包里有无清单文件（应进清单或属运行期）：%s" % unlisted[:5])

    for rel, (h, n) in list(code.items()) + list(data.items()):
        p = os.path.join(HERE, rel.replace("/", os.sep))
        if not os.path.exists(p):
            missing.append(rel)
            continue
        if os.path.getsize(p) != n:
            fails.append("字节数不符：%s" % rel)
            continue
        if hashlib.sha256(open(p, "rb").read()).hexdigest() != h:
            fails.append("sha 不符：%s" % rel)
    if missing:
        fails.append("清单引用但包里没有：%s" % missing[:5])

    if not quiet:
        print("代码与配置 %d 条 / 数据底座 %d 条 / 合计 %d 条" % (len(code), len(data), len(listed)))
    if fails:
        for f in fails[:12]:
            print("FAIL " + f)
        print("VERIFY_PACKAGE=FAIL fail=%d" % len(fails))
        return 1
    print("VERIFY_PACKAGE=PASS code=%d data=%d" % (len(code), len(data)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
'''


def write_manifest(dst):
    """两份清单分工（Chief 2026-11-11 定）：代码/配置与数据底座分开，各自声明覆盖范围。

    底座一旦被替换，合盛路 10,263,884.88 → 9,699,371.21 就复现不出来，而代码清单核不出来。
    """
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    code = _sha_rows(dst, skip_root_out=True)
    n1 = _write_sums(os.path.join(dst, "SHA256SUMS.txt"), [
        "# release 代码与配置清单（tools\\make_release.py 生成，%s）" % stamp,
        "# 覆盖范围：除 out\\ 与 _tmp 外的全部随包文件（脚本/模板/入口/文档/自测）。",
        "# 数据底座不含在内，见 DATA_SHA256SUMS.txt（两份清单互不重叠、合起来覆盖全部随包文件）。",
        "# 格式：sha256  字节数  相对路径",
        ""], code)
    data = _sha_rows(dst, only_out=True)
    n2 = _write_sums(os.path.join(dst, "DATA_SHA256SUMS.txt"), [
        "# release 数据底座清单（tools\\make_release.py 生成，%s）" % stamp,
        "# 覆盖范围：out\\ 下的随包数据件（底座、索引、示例工程、登记表、标准件），大文件只记 sha256 与字节数。",
        "# 与 SHA256SUMS.txt（代码与配置）分工：替换其中任何一个，合盛路 10,263,884.88 → 9,699,371.21 即不成立。",
        "# 运行期产物（out\\reports、out\\diagnostics、out\\web_log、out\\projects\\local、_tmp）不在两份清单内。",
        "# 格式：sha256  字节数  相对路径",
        ""], data)
    return n1, n2


def sweep_bytecode():
    """删掉 release 内的 __pycache__ 与 .pyc/.pyo（入口脚本会在这里落缓存）。"""
    n_pyc = n_dir = 0
    for root, dirs, fs in os.walk(REL):
        for d in list(dirs):
            if d == "__pycache__":
                shutil.rmtree(os.path.join(root, d), ignore_errors=True)
                dirs.remove(d)
                n_dir += 1
        for fn in fs:
            if fn.endswith((".pyc", ".pyo")):
                try:
                    os.remove(os.path.join(root, fn))
                    n_pyc += 1
                except OSError:
                    pass
    return n_pyc, n_dir


def main():
    if os.path.isdir(REL):
        shutil.rmtree(REL)
    os.makedirs(REL)
    for src, dst in FILES:
        s = os.path.join(ROOT, src)
        d = os.path.join(REL, dst)
        os.makedirs(os.path.dirname(d), exist_ok=True)
        shutil.copy2(s, d)
        print("  copy %s (%.1f KB)" % (dst, os.path.getsize(d) / 1024))
    for src, dst in TREES:
        s = os.path.join(ROOT, src)
        d = os.path.join(REL, dst)
        if not os.path.isdir(s):
            raise SystemExit("缺目录：%s" % src)
        n = 0
        for root, dirs, fs in os.walk(s):
            dirs[:] = [x for x in dirs if x != "__pycache__"]
            rel = os.path.relpath(root, s)
            for fn in fs:
                if fn.endswith((".pyc", ".pyo")):
                    continue
                sd = os.path.join(root, fn)
                dd = os.path.join(d, rel, fn) if rel != "." else os.path.join(d, fn)
                os.makedirs(os.path.dirname(dd), exist_ok=True)
                shutil.copy2(sd, dd)
                n += 1
        print("  tree %s (%d 文件)" % (dst, n))
    build_slim_gld(os.path.join(REL, "out", "gld.sqlite"))
    build_slim_index(os.path.join(REL, "out", "gld_子目索引.csv"))
    write_bat(os.path.join(REL, "start_web.bat"))
    write_diag_bat(os.path.join(REL, "诊断包.bat"))
    write_manual(os.path.join(REL, "使用说明.md"))
    io.open(os.path.join(REL, "release_selftest.py"), "w", encoding="utf-8").write(SELFTEST)
    print("  release_selftest.py")
    io.open(os.path.join(REL, "verify_package.py"), "w", encoding="utf-8").write(VERIFY_PKG)
    print("  verify_package.py（独立核验两份清单，可单独发人）")
    os.makedirs(os.path.join(REL, "_tmp"), exist_ok=True)
    n_pyc, n_dir = sweep_bytecode()
    n_code, n_data = write_manifest(REL)
    total = sum(os.path.getsize(os.path.join(r, f))
                for r, _, fs in os.walk(REL) for f in fs)
    print("")
    print("  重建后清扫：__pycache__ %d 个 / 字节码 %d 个（整目录先删除再重建，正常应为 0；"
          "非 0 说明有进程正在往里写）" % (n_dir, n_pyc))
    print("  清单分工：代码与配置 %d 条 / 数据底座 %d 条" % (n_code, n_data))
    print("RELEASE=%s 文件=%d 体积=%.1f MB" % (
        REL, sum(len(fs) for _, _, fs in os.walk(REL)), total / 1024 / 1024))
    left = [os.path.join(r, f) for r, _, fs in os.walk(REL) for f in fs
            if f.endswith((".pyc", ".pyo"))]
    if left:
        print("MAKE_RELEASE=FAIL 仍含字节码：%s" % left[:5])
        return 1
    need = [os.path.join(REL, "out", "gld.sqlite"),
            os.path.join(REL, "out", "projects", "real", "白改黑-合盛路", "project.db")]
    missing = [p for p in need if p not in [os.path.join(REL, r.replace("/", os.sep))
                                            for r, _h, _n in _sha_rows(REL, only_out=True)]]
    if n_data < 9 or missing:
        print("MAKE_RELEASE=FAIL 数据底座清单不完整（%d 条，缺 %s）" % (n_data, missing))
        return 1
    print("MAKE_RELEASE=PASS")


if __name__ == "__main__":
    main()
