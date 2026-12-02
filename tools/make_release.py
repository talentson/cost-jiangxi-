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
import ast
import hashlib
import io
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REL = os.path.join(ROOT, "release")
TEMP = os.path.join(ROOT, "_tmp")
os.makedirs(TEMP, exist_ok=True)

FILES = [
    ("tools\\cli.py", "tools\\cli.py"),
    ("tools\\pricing_cli.py", "tools\\pricing_cli.py"),
    # cli.py fee 按路径 importlib 加载此门禁（qa 目录不整包入包，单件随产品走）
    ("tools\\qa\\total_gate.py", "tools\\qa\\total_gate.py"),
    ("tools\\engine\\calc_boq_poc.py", "tools\\engine\\calc_boq_poc.py"),
    ("tools\\engine\\conv_selector.py", "tools\\engine\\conv_selector.py"),
    ("tools\\engine\\boq_xlsx.py", "tools\\engine\\boq_xlsx.py"),
    ("tools\\engine\\quota_lib.py", "tools\\engine\\quota_lib.py"),
    ("tools\\lib\\sqopen.py", "tools\\lib\\sqopen.py"),
    ("tools\\lib\\__init__.py", "tools\\lib\\__init__.py"),
    ("tools\\import_\\gbq_xls.py", "tools\\import_\\gbq_xls.py"),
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
    ("out\\sjms_quota.sqlite", "out\\sjms_quota.sqlite"),
    # v1 jx-2013-2004 组价硬依赖（fee_program.FEE_CSV_2004）；缺件 /price 422
    ("out\\取费程序_江西2004.csv", "out\\取费程序_江西2004.csv"),
    ("samples\\导出\\gbq_all\\19#楼室外钢梯\\19#楼室外钢梯.xls",
     "out\\samples\\v1_import_sample.xls"),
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

# 产品代码按**目录整带走**（依赖闭包），不再逐个文件登记。
# 2026-11-16 的教训：包内 tools\reports 只有 7 个 .py，而 gen_reports / gen_settle_reports
# 在模块级 `import proj_summary`，包里没有这个模块 —— 用户在包里点「报表」得到的是
# `No module named 'proj_summary'`，而 67 项门禁全绿：报表这条路在包内从没被 import 过一次。
# 逐个白名单必然复漏（新增依赖时没人会记得改白名单），所以改成目录级 + 机械闭包判据（见 check_import_closure）。
PKG_DIRS = [
    "tools\\engine",
    "tools\\interface",
    "tools\\lib",
    "tools\\libreoffice",
    "tools\\reports",
    "tools\\web",
    "tools\\model",
    "tools\\import_",
]
# 只排除备份与临时件：产品文件一律带走
PKG_SKIP_RE = re.compile(r"(_bak_|_bak\.|_bak$|\.bak$|^_bak|^backup_pre|_old\.|_tmp_|_mod_|~\$?$)")
# 产品目录里的开发期脚本不是产品路径（probe_/selftest_/check_/fix_/diag_/gate_/matrix_/demo_run）
PKG_DEV_RE = re.compile(r"^(selftest_|check_|probe_|fix_|diag_|gate_|matrix_|demo_run|g9_min_)")
PKG_DEV_DIRS = {"tools\\engine"}          # web\selftest_ui.py 是随包件，不在此规则内

# 一次性取证脚本（硬编码工作区绝对路径 + 模块级连真实库 + 依赖已删除接口），不是产品路径。
# chain_rebar：2026-11-11 钢筋换算链路取证，用的 info_price.InfoPrice 只存在于 _bak_ 备份。
PKG_ONEOFF = {
    "tools\\reports\\chain_rebar.py",
}

# 四项发布契约资产：包内相对路径 → 构建源路径。v1/模型来自整目录复制，也必须先验源。
REQUIRED_ASSET_SOURCES = {
    "tools/web/v1_workbench.py": r"tools\web\v1_workbench.py",
    "tools/model/project.py": r"tools\model\project.py",
    "out/sjms_quota.sqlite": r"out\sjms_quota.sqlite",
    "out/samples/v1_import_sample.xls":
        r"samples\导出\gbq_all\19#楼室外钢梯\19#楼室外钢梯.xls",
}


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


def _write_bat_template(dst, name):
    """Copy the versioned BAT through an explicit GBK+CRLF byte boundary."""
    template = os.path.join(os.path.dirname(os.path.abspath(__file__)), "release", name)
    with io.open(template, encoding="gbk", newline=None) as f:
        text = f.read()
    raw = text.replace("\r\n", "\n").replace("\r", "\n").encode("gbk")
    raw = raw.replace(b"\n", b"\r\n")
    with open(dst, "wb") as f:
        f.write(raw)


def write_bat(dst):
    _write_bat_template(dst, "start_web.bat")
    print("  start_web.bat（相对路径，GBK+CRLF）")


def write_diag_bat(dst):
    """一键导出诊断包（不需服务在跑）：给用户反馈问题用。"""
    _write_bat_template(dst, "diag.bat")
    print("  诊断包.bat（离线导出，GBK+CRLF）")


MANUAL = """# 使用说明（MVP · 江西 2013 清单 / 2004·2017 定额）

> 本地自用、开源。无需安装数据库；LibreOffice 26.2 只用于出 PDF/ODS。
> 本目录是**可整体拷贝**的绿色包：路径含中文/空格也能跑（`start_web.bat` 全部用 `%~dp0` 相对路径）。

## 1. 启动

双击 `start_web.bat`（或命令行 `start_web.bat 8766` 换端口）。它会：
1) 设 `JXJIA_WS` 指向本目录、`TEMP`=本目录 `_tmp`，启用 Python UTF-8 模式并禁写字节码；
2) 先预检 Python、fastapi/uvicorn/openpyxl/xlrd 与 v1/模型导入；`start_web.bat --check` 到此退出，不开浏览器、不起服务；
3) 预检通过后才清 soffice 残留、3 秒后自动打开 http://127.0.0.1:8765/ ；
4) 前台启动 uvicorn（关窗口即停）。

解释器依次选：已设置的 `JXJIA_PY` → 本目录 `.venv\\Scripts\\python.exe` → `where python.exe` 的首个结果。无可用解释器退出码 3；依赖或模块导入失败退出码 4。
依赖：Python 3.12 + fastapi/uvicorn/openpyxl/xlrd/pymupdf（venv 已装）；出 PDF 需 LibreOffice 26.2。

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
$root = if ($PSScriptRoot) { $PSScriptRoot } else { (Get-Location).Path }
$py = Join-Path $root '.venv\\Scripts\\python.exe'
if (-not (Test-Path $py)) { $py = (Get-Command python.exe).Source }
& $py (Join-Path $root 'tools\\reports\\gen_real_audit.py') --dir (Join-Path $root 'out\\projects\\real\\白改黑-合盛路')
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

`start_web.bat` / `诊断包.bat` 都设了 `PYTHONUTF8=1`、`PYTHONDONTWRITEBYTECODE=1`（包里不留 `__pycache__`）与 `PYTHONIOENCODING=gbk:replace`。BAT 模板本身是 GBK+CRLF，cmd 窗口保持 cp936，Python 控制台输出按 GBK 适配；`:replace` 保证个别 GBK 没有的符号变成 `?` 而不是抛 `UnicodeEncodeError` 中断脚本。行尾是单一 CRLF（早先写成 CRCRLF，cmd 里每行之间会多一个空行）。

## 6. 边界（硬约束）

1. **2024 口径一律「待核实」**，单位/规则不得用于计算，不出审定件；
2. **2017 单价「源自源表·未复算」**（SRC_COPIED），REAL 仅限 2004（基价=Σ消耗量×单价复算通过），两者不混列；
3. 无价材料「待询价」不进合计；不得写 0 冒充有价；
4. `out\\gld.sqlite` 只读（精简库仅含换算/子目/材料三表）；派生数据另建库；
5. 组价缺消耗量时单价列标「待消耗量/PENDING」，不编价。

## 6b. 已知边界（先说清软件不能做什么，2026-11-16 实测）

1. **真实广联达导出件算不出总造价**：本机真实工程（`out\\projects\\real` 共 **15 个**）中，
   **13 个能算到分部分项、0 个能出总造价**。原因：`project_summary` 里「单价措施段的人工费」基本全为 NULL
   （那一行在源件里就是空值）。软件不补猜，按契约写「缺源·不出数到总造价」，原因显示在页面上。
   最接近能出数的是「白改黑-滨江西路」——只缺「其他项目」这一行；**但不得给它补数**：
   补了就是编数据，也会让「真实件缺源」这条边界失去证据；
2. **换算只有约 24% 的定额能真正改变单价**：抽样 3,000 个可换算编号，只有 721 个同时具备
   「标准换算规则」与「基价/人工拆分」两套数据。页面会在规则列表上**先标「能否生效」**，
   标「无基价·换算不会生效」时可以先登记留痕，但金额以有基价的定额为准；
   （B1「单价措施人工」也是同一形状：盘点中只有 3 个库有值，其中唯一的真实件「滨江西路」缺 O ——
    **差一行即可出总造价，但不得补 O**：补了就是编数据，且会让「真实件缺源」这条边界失去证据）
3. **广联达工程封顶在骨架**：清单（编码/名称/特征/单位/工程量）与定额（编号/名称/章节/单位）可读、
   可出表-08 骨架、可作审核对照；**不做组价、不出总造价、不与广联达表-04 对账**（§41 降级承诺）；
4. **编辑差额与结算审减不可互算**：前者是「编辑后 − 编辑前总造价」，后者是「送审 − 审定」，
   后者含 0.945 下浮与措施/规费/税金；两者相等属巧合，不可当校验关系。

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

用法：& $py '<release>\release_selftest.py'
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
REQUIRED_ASSETS = (
    "tools/web/v1_workbench.py",
    "tools/model/project.py",
    "out/sjms_quota.sqlite",
    "out/samples/v1_import_sample.xls",
)
PACKAGE_MANIFEST = "PACKAGE_MANIFEST.json"


def check_v1_assets(dst):
    """启动 Web 前检查四件必需资产；缺件必须带包内绝对路径。"""
    errors = []
    for rel in REQUIRED_ASSETS:
        path = os.path.join(dst, rel.replace("/", os.sep))
        if not os.path.isfile(path):
            errors.append("缺 v1 必需资产：%s（%s）" % (rel, path))
    return errors


def check_quota_database(dst):
    """完整定额库必须存在且 quota 表可读；不以 SKIP 代替缺库。"""
    path = os.path.join(dst, "out", "sjms_quota.sqlite")
    if not os.path.isfile(path):
        return False, "完整定额库不存在：%s" % path
    try:
        import sqlite3
        con = sqlite3.connect("file:%s?mode=ro" % path.replace("\\", "/"), uri=True)
        try:
            rows = con.execute("select count(*) from quota").fetchone()[0]
        finally:
            con.close()
        return rows > 0, "quota 表 %d 行：%s" % (rows, path)
    except Exception as exc:
        return False, "完整定额库 quota 表不可读：%s：%s" % (path, exc)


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


def put(url, obj, timeout=30):
    data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="PUT",
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def v1_api_smoke(base_url, dst, raw, get, post, put):
    """真实样本 → 清空 → 真实候选 → 确认 → 组价；返回 (名称, 通过, 详情)。"""
    checks = []
    bill_code = "011503001001"
    system_id = "jx-2013-2004"

    def result(name, ok, detail=""):
        checks.append((name, bool(ok), detail))
        return ok

    def decode(name, text):
        try:
            value = json.loads(text)
        except Exception as exc:
            result(name, False, "响应不是 JSON：%s：%s" % (exc, text[:160]))
            return {}
        return value if isinstance(value, dict) else {}

    status, text = raw(base_url + "/api/v1/systems")
    systems = decode("v1 体系登记 /api/v1/systems 200", text)
    if not result("v1 体系登记 /api/v1/systems 200 且含 jx-2013-2004",
                  status == 200 and any(x.get("system_id") == system_id
                                       for x in systems.get("systems") or []),
                  "status=%s body=%s" % (status, text[:200])):
        return checks

    sample = os.path.join(dst, "out", "samples", "v1_import_sample.xls")
    status, text = post(base_url + "/api/v1/import",
                        {"path": sample, "system_id": system_id}, timeout=180)
    imported = decode("v1 真实样本导入 200", text)
    project_id = imported.get("project_id")
    if not result("v1 真实样本导入 200 且返回 project_id",
                  status == 200 and bool(project_id),
                  "status=%s body=%s" % (status, text[:240])):
        return checks
    project_path = "/api/v1/projects/%s" % urllib.request.quote(str(project_id), safe="")
    bill_path = project_path + "/bills/" + bill_code

    status, text = put(base_url + bill_path + "/quotas", {"quotas": []})
    if not result("v1 清空目标清单套法 200", status == 200,
                  "status=%s body=%s" % (status, text[:200])):
        return checks
    try:
        suggested = get(base_url + bill_path + "/suggest", timeout=180)
    except Exception as exc:
        return checks + [("v1 目标清单候选非空", False, "suggest 失败：%s" % exc)]
    candidates = suggested.get("candidates") if isinstance(suggested, dict) else None
    if not result("v1 目标清单候选非空", isinstance(candidates, list) and bool(candidates),
                  "候选为空：%s" % str(suggested)[:240]):
        return checks
    first = candidates[0]
    if not isinstance(first, dict) or not first.get("no"):
        return checks + [("v1 目标清单候选非空", False, "首个候选缺 no：%s" % first)]
    qty = first["qty"] if "qty" in first else "1"
    status, text = post(base_url + bill_path + "/confirm",
                        {"quotas": [{"no": first["no"], "qty": qty}]}, timeout=180)
    if not result("v1 确认首个真实候选 200", status == 200,
                  "status=%s body=%s" % (status, text[:200])):
        return checks

    status, text = post(base_url + project_path + "/price",
                        {"system_id": system_id, "profession": "金属结构制作安装工程"},
                        timeout=300)
    priced = decode("v1 确认后组价 200", text)
    missing = priced.get("missing")
    result("v1 确认后组价 200 且目标不在 missing",
           status == 200 and isinstance(missing, list) and bill_code not in missing,
           "status=%s missing=%s body=%s" % (status, missing, text[:240]))
    return checks


def quota_fee_smoke(dst, work, env):
    """在 _tmp 工程副本上跑真实 quota CLI，并按工程源值复算 fee_result。"""
    checks = []
    source = os.path.join(dst, "out", "projects", "real", "白改黑-合盛路")
    probe = os.path.join(work, "quota_probe")
    shutil.rmtree(probe, ignore_errors=True)
    try:
        shutil.copytree(source, probe)
        run_env = dict(env)
        run_env["JXJIA_WS"] = dst
        run_env["TEMP"] = run_env["TMP"] = work
        proc = subprocess.run([PY, os.path.join(dst, "tools", "cli.py"), "fee",
                               "--dir", probe, "--mode", "quota", "--regime", "2013"],
                              capture_output=True, timeout=900, env=run_env, cwd=dst)
        output = ((proc.stdout or b"").decode("utf-8", "replace")
                  + (proc.stderr or b"").decode("utf-8", "replace"))
        import sqlite3
        con = sqlite3.connect("file:%s?mode=ro" %
                              os.path.join(probe, "project.db").replace("\\", "/"), uri=True)
        try:
            last = con.execute("select total, payload from fee_result where regime='2013' "
                               "order by id desc limit 1").fetchone()
            src = {}
            for label, seq, src_row, amount in con.execute(
                    "select label, seq, src_row, amount from project_summary where label like "
                    "'%其他项目清单计价合计%' or label like '%单价措施项目清单计价合计%'"):
                src[label] = {"seq": seq, "src_row": src_row, "amount": amount}
        finally:
            con.close()
    except Exception as exc:
        return [("quota 模式 CLI 与 fee_result 可读", False, str(exc))]
    finally:
        shutil.rmtree(probe, ignore_errors=True)

    if last is None:
        checks.append(("quota 模式产生可读 fee_result", False, "fee_result 无 2013 结果行"))
        return checks
    payload = json.loads(last[1] or "{}")
    rows = payload.get("rows") or []
    by = {x[1]: x[2] for x in rows if isinstance(x, list) and len(x) >= 3}
    noneish = lambda value: value is None or value == "None" or value == ""
    no_total = noneish(last[0]) or not by or any(noneish(v) for v in by.values())
    explicit = "TOTAL_UNVERIFIED" in output or "FEE_RESULT=SKIP" in output
    cli_ok = proc.returncode == 0 if not no_total else proc.returncode in (1, 2) and explicit
    if not cli_ok:
        checks.append(("quota 模式 CLI 退出码与结果契约",
                         False, "rc=%s no_total=%s marker=%s tail=%s" %
                         (proc.returncode, no_total, explicit, output[-240:].replace("\n", " "))))
    else:
        checks.append(("quota 模式 CLI 退出码与结果契约", True,
                       "rc=%s no_total=%s marker=%s" % (proc.returncode, no_total, explicit)))
    if no_total:
        if not explicit:
            checks.append(("fee_result 不出数必须带明确原因", False,
                             "既无 TOTAL_UNVERIFIED 也无 FEE_RESULT=SKIP"))
        else:
            checks.append(("fee_result 不出数必须带明确原因", True,
                           "total=%r 且已带 TOTAL_UNVERIFIED/FEE_RESULT=SKIP 标记" % (last[0],)))
        return checks

    other_key = next((k for k in src if "其他项目清单" in k), None)
    measure_key = next((k for k in src if "单价措施项目" in k), None)
    other_got = next((v for k, v in by.items() if k.startswith("其他项目费")), None)
    measure_got = next((v for k, v in by.items() if k.startswith("单价措施费")), None)
    other_src = (src.get(other_key) or {}).get("amount")
    measure_src = (src.get(measure_key) or {}).get("amount")
    if other_got != "%.2f" % float(other_src or 0):
        checks.append(("quota 其他项目费对齐 project_summary 源值", False,
                         "费用行=%s 源值=%s label=%s" % (other_got, other_src, other_key)))
    else:
        checks.append(("quota 其他项目费对齐 project_summary 源值", True,
                       "费用行=%s 源值=%s" % (other_got, other_src)))
    if measure_got != "%.2f" % float(measure_src or 0):
        checks.append(("quota 单价措施费对齐 project_summary 源值", False,
                         "费用行=%s 源值=%s label=%s" % (measure_got, measure_src, measure_key)))
    else:
        checks.append(("quota 单价措施费对齐 project_summary 源值", True,
                       "费用行=%s 源值=%s" % (measure_got, measure_src)))
    try:
        parts = [float(v) for k, v in by.items()
                 if not k.startswith("工程总造价") and not noneish(v)]
        total = next(float(v) for k, v in by.items()
                     if k.startswith("工程总造价") and not noneish(v))
        if not parts or abs(sum(parts) - total) > 0.01:
            checks.append(("fee_result 总造价等于各费用行之和", False,
                             "Σ=%s total=%s" % (round(sum(parts), 2), total)))
        else:
            checks.append(("fee_result 总造价等于各费用行之和", True,
                           "Σ=%s total=%s" % (round(sum(parts), 2), total)))
    except Exception as exc:
        checks.append(("fee_result 总造价等于各费用行之和", False, str(exc)))
    return checks


def main():
    # 工作目录默认保留（验收现场就是证据，删了出问题没法复核）；要清理请显式 --clean
    _CLEAN = "--clean" in sys.argv[1:]
    base = os.environ.get("TEMP") or tempfile.gettempdir()
    os.makedirs(base, exist_ok=True)
    # 干净目录：中文 + 空格（验证路径不崩）
    work = tempfile.mkdtemp(prefix="MVP 验收 ", dir=base)
    dst = os.path.join(work, "计价 MVP")
    shutil.copytree(HERE, dst)
    print("COPY ->", dst)
    os.environ["JXJIA_WS"] = dst
    os.environ["JXJIA_TEMP"] = os.path.join(dst, "_tmp")
    os.environ["JX_V1_PROJECT_ROOT"] = os.path.join(dst, "_tmp", "v1_projects")
    os.makedirs(os.environ["JXJIA_TEMP"], exist_ok=True)

    asset_errors = check_v1_assets(dst)
    for error in asset_errors:
        chk("v1 入口/模型/完整定额库/样本随包", False, error)
    quota_ok, quota_detail = check_quota_database(dst)
    chk("完整定额库 quota 表可读", quota_ok, quota_detail)
    if asset_errors or not quota_ok:
        print("RELEASE_SELFTEST=FAIL pass=%d fail=%d skip=0（na 0 / unknown 0）"
              % (len(OK), len(BAD) + 1))
        print("FAILED: v1/模型/完整定额库/样本前置门禁")
        print("工作目录保留：" + work)
        return 1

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
        # ---- 打开广联达件：包内可复现的坏输入契约 ----
        import base64 as _b64

        def _post_json(_path, _obj, _timeout=120):
            _d = json.dumps(_obj, ensure_ascii=False).encode("utf-8")
            _req = urllib.request.Request(base_url + _path, data=_d, method="POST",
                                          headers={"Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(_req, timeout=_timeout) as _r:
                    return _r.status, json.loads(_r.read().decode("utf-8"))
            except urllib.error.HTTPError as _e2:
                return _e2.code, json.loads(_e2.read().decode("utf-8"))

        _st, _d = _post_json("/api/open/gbq",
                             {"name": "fake.xls", "data_b64": _b64.b64encode(b"not an ole2" * 8).decode()})
        _er = (_d or {}).get("error") or {}
        chk("打开广联达件：坏 .xls → 400 + 信封（code/message/hint，不吐栈）",
            _st == 400 and (_d or {}).get("ok") is False and _er.get("code") == "E_GBQ_UNREADABLE"
            and bool(_er.get("message")) and bool(_er.get("hint"))
            and "Traceback" not in json.dumps(_d, ensure_ascii=False),
            str(_d)[:240])
        _st, _d = _post_json("/api/open/gbq",
                             {"name": "a.doc", "data_b64": _b64.b64encode(b"x" * 32).decode()})
        _er = (_d or {}).get("error") or {}
        chk("打开广联达件：不支持的类型 → 400 + 信封（E_BAD_EXT）",
            _st == 400 and _er.get("code") == "E_BAD_EXT", str(_d)[:200])

        # ---- 包内 v1 真实链路：样本导入 → 候选 → 确认 → 组价 ----
        # 外部用户真实 GBQ4 不属于包内可验证能力；坏 xls/不支持类型仍必须在包内验。
        for name, ok, detail in v1_api_smoke(base_url, dst, raw, get, post, put):
            chk(name, ok, detail)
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

    # 报表出件链：包内 import 冒烟（2026-11-16 的洞）
    # 那一天 67 项全绿而包里报表一用就死：`gen_reports.py:44 import proj_summary` 在模块级，
    # 包内没有 proj_summary.py。根因不是漏登记一个文件，而是**这条路在包内从没被 import 过一次**。
    # LO_REEXEC=1 阻止 caliber_profile 把解释器换成 LibreOffice 的（换完相对路径立刻失效）。
    _env2 = dict(env)
    _env2["LO_REEXEC"] = "1"
    _smoke2 = r"""
import importlib, os, sys
sys.path[:0] = [os.path.join(os.getcwd(), "tools", "reports"),
                 os.path.join(os.getcwd(), "tools", "engine"),
                 os.path.join(os.getcwd(), "tools", "interface")]
mods = ["caliber_profile", "verify_caliber", "proj_summary", "std_tables", "std_rules",
        "gen_edit_diff", "fill_t05_header", "gen_reports", "gen_settle_reports",
        "gen_caliber_reports", "gen_real_audit"]
bad = []
for m in mods:
    try:
        importlib.import_module(m)
        print("OK  " + m)
    except Exception as e:
        bad.append("%s: %s: %s" % (m, type(e).__name__, e))
print("REPORT_IMPORT=%s n=%d bad=%d" % ("FAIL" if bad else "PASS", len(mods), len(bad)))
for b in bad:
    print("  BAD " + b)
sys.exit(1 if bad else 0)
"""
    r = subprocess.run([PY, "-c", _smoke2], capture_output=True, timeout=300, env=_env2, cwd=dst)
    o7 = (r.stdout or b"").decode("utf-8", "replace") + (r.stderr or b"").decode("utf-8", "replace")
    chk("包内报表出件链 import 冒烟（11 个模块：报表/结算/双口径/编辑台账/填数/审核）",
        r.returncode == 0 and "REPORT_IMPORT=PASS" in o7, o7[-500:])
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

    # ---- 完整库 quota 模式：包内工程副本真跑，并按源值复算；不出数也必须带明确原因 ----
    for name, ok, detail in quota_fee_smoke(dst, os.path.join(dst, "_tmp"), env):
        chk(name, ok, detail)

    # 开发期工具不进包（FILES 是白名单；这里把「有人把自测脚本登记进来」变成红灯）
    dev_tools = ("selftest_fee_mode_dispatch.py", "selftest_quota_miss.py",
                 "check_price_coverage_caliber.py", "qa_run.py", "qa_independent.py")
    found = [fn for fn in dev_tools
             if any(f == fn for _r, _d, fs in os.walk(dst) for f in fs)]
    chk("开发期自测工具不进包（%d 个抽查）" % len(dev_tools), not found, str(found))

    # 开发期规则源不进包；作废值残留（打包时判）仍是 make_release 的硬门禁。
    # 包内只核验这条边界，不把无法重跑的构建期扫描冒充成包内 PASS。
    chk("作废值残留（打包时判）：开发期规则源不进包",
        not os.path.exists(os.path.join(dst, "tools", "real", "check_deprecated_values.py")))

    print("")
    _unk = [s for s in SKIPPED if s[2] == "unknown"]
    _na = [s for s in SKIPPED if s[2] == "na"]
    if BAD:
        status, rc = "FAIL", 1
    elif _unk:
        status, rc = "INCOMPLETE", 3     # 有判不了的：不知道就不许 exit 0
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
    print("工作目录" + ("（--clean 将删除）：" if _CLEAN else "保留：") + work)
    if _CLEAN:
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
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CODE_MAN = "SHA256SUMS.txt"
DATA_MAN = "DATA_SHA256SUMS.txt"
SELF = "verify_package.py"
PACKAGE_MANIFEST = "PACKAGE_MANIFEST.json"
REQUIRED_ASSETS = (
    "tools/web/v1_workbench.py",
    "tools/model/project.py",
    "out/sjms_quota.sqlite",
    "out/samples/v1_import_sample.xls",
)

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


def check_v1_assets(pkg):
    """独立核验 v1 四件资产与 PACKAGE_MANIFEST 必需字段；缺件不降级为 NA。"""
    errors = []
    for rel in REQUIRED_ASSETS:
        path = os.path.join(pkg, rel.replace("/", os.sep))
        if not os.path.isfile(path):
            errors.append("缺 v1 必需资产：%s（%s）" % (rel, path))
    manifest = os.path.join(pkg, PACKAGE_MANIFEST)
    if not os.path.isfile(manifest):
        return errors + ["缺包状态清单：%s" % manifest]
    try:
        with io.open(manifest, encoding="utf-8") as fh:
            doc = json.load(fh)
    except Exception as exc:
        return errors + ["%s 不可读：%s" % (manifest, exc)]
    if not isinstance(doc, dict):
        return errors + ["%s 顶层必须是对象" % manifest]
    for field in ("required_assets", "assets", "v1", "quota_db"):
        if field not in doc:
            errors.append("%s 缺必需字段 %s" % (PACKAGE_MANIFEST, field))
    declared = doc.get("required_assets")
    if not isinstance(declared, list) or any(rel not in declared for rel in REQUIRED_ASSETS):
        errors.append("%s.required_assets 未声明全部 v1 资产" % PACKAGE_MANIFEST)
    assets = doc.get("assets")
    if not isinstance(assets, dict):
        errors.append("%s.assets 必须是对象" % PACKAGE_MANIFEST)
    else:
        for rel in REQUIRED_ASSETS:
            record = assets.get(rel)
            if not isinstance(record, dict) or record.get("path") != rel:
                errors.append("%s.assets 缺或路径不符：%s" % (PACKAGE_MANIFEST, rel))
    v1 = doc.get("v1")
    if not isinstance(v1, dict) or any(v1.get(k) != rel for k, rel in (
            ("entry", REQUIRED_ASSETS[0]), ("model", REQUIRED_ASSETS[1]),
            ("sample", REQUIRED_ASSETS[3]))):
        errors.append("%s.v1 entry/model/sample 路径不符" % PACKAGE_MANIFEST)
    quota = doc.get("quota_db")
    if not isinstance(quota, dict) or quota.get("path") != REQUIRED_ASSETS[2]:
        errors.append("%s.quota_db.path 必须为 %s" % (PACKAGE_MANIFEST, REQUIRED_ASSETS[2]))
    return errors


def main(argv):
    quiet = "--quiet" in argv
    asset_errors = check_v1_assets(HERE)
    if asset_errors:
        for error in asset_errors:
            print("FAIL " + error)
        print("VERIFY_PACKAGE=FAIL fail=%d" % len(asset_errors))
        return 1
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


def _required_asset_record(dst, rel):
    p = os.path.join(dst, rel.replace("/", os.sep))
    if not os.path.isfile(p):
        raise SystemExit("缺必需资产：%s" % rel)
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return {"path": rel, "bytes": os.path.getsize(p), "sha256": h.hexdigest()}


def write_package_manifest(dst):
    """包内状态清单（Chief 2026-11-19 第 1 条）。

    没有它，包里跑出的任何结论都挂不到具体状态上——「这份包是哪个 HEAD、工作树脏不脏」
    只能靠猜，又是一个没有范围的数字。**包是快照，不是验收**：dirty 就明写 dirty。
    """
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    head, dirty = "", True
    try:
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT,
                              capture_output=True, text=True).stdout.strip()
        st = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT,
                            capture_output=True, text=True).stdout.strip()
        dirty = bool(st)
    except Exception:                                  # 没有 git 也不能让打包失败
        head = ""
    tools_py = {}
    base = os.path.join(dst, "tools")
    for root, dirs, fs in os.walk(base):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for fn in sorted(fs):
            if not fn.endswith(".py"):
                continue
            p = os.path.join(root, fn)
            rel = os.path.relpath(p, dst).replace("\\", "/")
            h = hashlib.sha256()
            with open(p, "rb") as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    h.update(chunk)
            tools_py[rel] = h.hexdigest()[:8]
    required_assets = tuple(REQUIRED_ASSET_SOURCES)
    assets = {rel: _required_asset_record(dst, rel) for rel in required_assets}
    quota_path = os.path.join(dst, "out", "sjms_quota.sqlite")
    con = sqlite3.connect("file:%s?mode=ro" % quota_path.replace("\\", "/"), uri=True)
    try:
        quota_rows = con.execute("select count(*) from quota").fetchone()[0]
        ref_rows = con.execute("select count(*) from bill_quota_ref_all").fetchone()[0]
    finally:
        con.close()
    quota_db = dict(assets["out/sjms_quota.sqlite"])
    quota_db.update({"quota_rows": quota_rows, "bill_quota_ref_all_rows": ref_rows})
    doc = {
        "generated_at": stamp,
        "git_head": head or "unknown",
        "git_state": "dirty" if dirty else "clean",
        "git_note": ("包是快照，不是验收：dirty 表示打包时工作树有未提交改动，"
                     "包内结论只对这份快照成立；包内自测绿只证明包自洽，不证明 git 里的状态"),
        "tools_py_count": len(tools_py),
        "tools_py_sha8": tools_py,
        "required_assets": list(required_assets),
        "assets": assets,
        "data_asset_count": sum(rel.startswith("out/") for rel in required_assets),
        "quota_db": quota_db,
        "v1": {
            "entry": "tools/web/v1_workbench.py",
            "model": "tools/model/project.py",
            "sample": "out/samples/v1_import_sample.xls",
        },
    }
    io.open(os.path.join(dst, "PACKAGE_MANIFEST.json"), "w", encoding="utf-8").write(
        json.dumps(doc, ensure_ascii=False, indent=2))
    print("  PACKAGE_MANIFEST.json（git=%s/%s ｜ tools/*.py %d 个 sha8）"
          % ((head[:8] or "unknown"), doc["git_state"], len(tools_py)))
    return doc


def sweep_bytecode(dst=None):
    """删掉指定发布目录内的 __pycache__ 与 .pyc/.pyo；默认 REL 仅为兼容旧调用。"""
    dst = dst or REL
    n_pyc = n_dir = 0
    for root, dirs, fs in os.walk(dst):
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


def copy_pkg_dir(rel_dir, dst=None):
    """把一个产品代码目录整带走（只排除备份/临时/字节码/开发期脚本），返回文件数。"""
    dst = dst or REL
    s = os.path.join(ROOT, rel_dir)
    if not os.path.isdir(s):
        raise SystemExit("缺目录：%s" % rel_dir)
    n = 0
    for root, dirs, fs in os.walk(s):
        dirs[:] = [x for x in dirs if x != "__pycache__"]
        r = os.path.relpath(root, ROOT)
        for fn in fs:
            if fn.endswith((".pyc", ".pyo")):
                continue
            if PKG_SKIP_RE.search(fn):
                continue
            if os.path.join(r, fn) in PKG_ONEOFF:
                continue
            if rel_dir in PKG_DEV_DIRS and fn.endswith(".py") and PKG_DEV_RE.match(fn):
                continue
            sd = os.path.join(root, fn)
            dd = os.path.join(dst, r, fn)
            os.makedirs(os.path.dirname(dd), exist_ok=True)
            shutil.copy2(sd, dd)
            n += 1
    return n


def check_import_closure(dst=None):
    """机械判据：包内每个 .py 的 import 若指向工作区 tools 下的模块，则该模块必须在包里。

    这是「逐个白名单」的替代：不靠记得改名单，靠算。
    只看顶层 import 名（按名匹配 tools\\**\\<name>.py）；找不到来源的不算缺（标准库/第三方/内置）。
    """
    dst = dst or REL
    ws_mod = {}
    for root, dirs, fs in os.walk(os.path.join(ROOT, "tools")):
        dirs[:] = [x for x in dirs if x not in ("__pycache__", "real", "qa", "info_price",
                                                "pylibs", "shadow", "validation")]
        for fn in fs:
            if fn.endswith(".py"):
                ws_mod.setdefault(fn[:-3], set()).add(os.path.join(root, fn))
    pkg_mod = set()
    pkg_py = []
    for root, dirs, fs in os.walk(dst):
        dirs[:] = [x for x in dirs if x != "__pycache__"]
        for fn in fs:
            if fn.endswith(".py"):
                pkg_mod.add(fn[:-3])
                pkg_py.append(os.path.join(root, fn))
    missing = {}
    for p in pkg_py:
        try:
            tree = ast.parse(io.open(p, encoding="utf-8", errors="replace").read(), p)
        except SyntaxError:
            continue
        names = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    names.add(a.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom):
                if node.level:
                    continue                 # 相对导入由包结构保证
                if node.module:
                    names.add(node.module.split(".")[0])
        for nm in names:
            if nm in pkg_mod or nm not in ws_mod:
                continue
            missing.setdefault(nm, []).append(os.path.relpath(p, dst).replace("\\", "/"))
    return missing, len(pkg_py)


def build_package(dst):
    """把发布包组装到独立 stage；此函数不触碰正式 release 目录。"""
    os.makedirs(dst, exist_ok=True)
    for src, dst_rel in FILES:
        s = os.path.join(ROOT, src)
        d = os.path.join(dst, dst_rel)
        os.makedirs(os.path.dirname(d), exist_ok=True)
        shutil.copy2(s, d)
        print("  copy %s (%.1f KB)" % (dst_rel, os.path.getsize(d) / 1024))
    for src, dst_rel in TREES:
        s = os.path.join(ROOT, src)
        d = os.path.join(dst, dst_rel)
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
        print("  tree %s (%d 文件)" % (dst_rel, n))
    # 产品代码整目录带走（依赖闭包；逐个白名单是 2026-11-16 那个「包内点报表 No module named」的根因）
    for d in PKG_DIRS:
        n = copy_pkg_dir(d, dst)
        py = len([f for _r, _d, fs in os.walk(os.path.join(dst, d)) for f in fs if f.endswith(".py")])
        print("  pkgdir %-22s %3d 文件（其中 .py %d）" % (d, n, py))
    _miss, _npkg = check_import_closure(dst)
    print("  依赖闭包：包内 .py %d 个，指向工作区 tools 却不在包里的模块 %d 个 %s"
          % (_npkg, len(_miss), sorted(_miss)[:5] if _miss else ""))
    if _miss:
        for _m, _who in sorted(_miss.items()):
            print("    MISSING %-24s ← %s" % (_m, ", ".join(sorted(set(_who))[:3])))
        raise SystemExit("MAKE_RELEASE=FAIL 依赖闭包不全：包内代码 import 的模块没打进包")
    build_slim_gld(os.path.join(dst, "out", "gld.sqlite"))
    build_slim_index(os.path.join(dst, "out", "gld_子目索引.csv"))
    write_bat(os.path.join(dst, "start_web.bat"))
    write_diag_bat(os.path.join(dst, "诊断包.bat"))
    write_manual(os.path.join(dst, "使用说明.md"))
    io.open(os.path.join(dst, "release_selftest.py"), "w", encoding="utf-8").write(SELFTEST)
    print("  release_selftest.py")
    io.open(os.path.join(dst, "verify_package.py"), "w", encoding="utf-8").write(VERIFY_PKG)
    print("  verify_package.py（独立核验两份清单，可单独发人）")
    os.makedirs(os.path.join(dst, "_tmp"), exist_ok=True)
    n_pyc, n_dir = sweep_bytecode(dst)
    # 清单要在 PACKAGE_MANIFEST.json 之前写，否则 verify_package 会把新件当「清单外多余文件」
    pkg = write_package_manifest(dst)
    n_code, n_data = write_manifest(dst)
    total = sum(os.path.getsize(os.path.join(r, f))
                for r, _, fs in os.walk(dst) for f in fs)
    print("")
    print("  重建后清扫：__pycache__ %d 个 / 字节码 %d 个（独立 stage 重建，正常应为 0；"
          "非 0 说明有进程正在往里写）" % (n_dir, n_pyc))
    print("  清单分工：代码与配置 %d 条 / 数据底座 %d 条" % (n_code, n_data))
    print("RELEASE=%s 文件=%d 体积=%.1f MB" % (
        dst, sum(len(fs) for _, _, fs in os.walk(dst)), total / 1024 / 1024))
    left = [os.path.join(r, f) for r, _, fs in os.walk(dst) for f in fs
            if f.endswith((".pyc", ".pyo"))]
    if left:
        print("MAKE_RELEASE=FAIL 仍含字节码：%s" % left[:5])
        return 1
    need = [os.path.join(dst, "out", "gld.sqlite"),
            os.path.join(dst, "out", "projects", "real", "白改黑-合盛路", "project.db")]
    missing = [p for p in need if p not in [os.path.join(dst, r.replace("/", os.sep))
                                            for r, _h, _n in _sha_rows(dst, only_out=True)]]
    if n_data < 9 or missing:
        print("MAKE_RELEASE=FAIL 数据底座清单不完整（%d 条，缺 %s）" % (n_data, missing))
        return 1
    # ---- total 不得含常量（Chief 2026-11-16 第 5 条）----
    # 期望值全部从工程库现算，不把 2000 / 40000 写进判据：写进去等于把编造值抄一份当标准。
    #   ① 其他项目费 == project_summary「其他项目清单计价合计」（源行为空 → 0）
    #   ② 单价措施费 == project_summary「单价措施项目清单计价合计」（源行为空 → 0）
    #   ③ 工程总造价 == Σ 其余各费用行（total 必须能由 rows 复算）
    # 只在打包时判：这里能读到 out\sjms_quota.sqlite，quota 模式才组得出价。
    import sqlite3 as _sq
    import tempfile as _tf
    _hexdir = os.path.join(ROOT, "out", "projects", "real", "白改黑-合盛路")
    _probe = _tf.mkdtemp(prefix="quota_const_", dir=TEMP)
    _proj = os.path.join(_probe, "合盛路副本")
    try:
        shutil.copytree(_hexdir, _proj)
        _env = dict(os.environ)
        _env["PYTHONUTF8"] = "1"
        _env["JXJIA_WS"] = ROOT
        _env["TEMP"] = _env["TMP"] = TEMP
        _rc = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "cli.py"), "fee",
                              "--dir", _proj, "--mode", "quota", "--regime", "2013"],
                             capture_output=True, timeout=900, cwd=ROOT, env=_env)
        _out = ((_rc.stdout or b"").decode("utf-8", "replace")
                + (_rc.stderr or b"").decode("utf-8", "replace"))
        _con = _sq.connect(os.path.join(_proj, "project.db"))
        _last = _con.execute("select total, payload from fee_result where regime='2013' "
                             "order by id desc limit 1").fetchone()
        _src = {}
        for _lbl, _seq, _srow, _amt in _con.execute(
                "select label, seq, src_row, amount from project_summary where label like "
                "'%其他项目清单计价合计%' or label like '%单价措施项目清单计价合计%'"):
            _src[_lbl] = {"seq": _seq, "src_row": _srow, "amount": _amt}
        _m_sum = _con.execute("select sum(amount) from measure_item").fetchone()[0]
        _m_total = _con.execute(
            "select amount from project_summary where label like '%措施项目合计%'").fetchone()
        # 差额能对上哪一行：差 71,054.12 恰等于「安全文明施工措施费」这种线索要直接报出来
        _all_sum = list(_con.execute("select label, seq, src_row, amount from project_summary "
                                     "where amount is not null"))
        _con.close()
        _rows = (json.loads(_last[1]) or {}).get("rows") or [] if _last else []
        _by = {x[1]: x[2] for x in _rows if isinstance(x, list) and len(x) >= 3}
        _o_key = next((k for k in _src if "其他项目清单" in k), None)
        _b_key = next((k for k in _src if "单价措施项目" in k), None)
        _o_src = (_src.get(_o_key) or {}).get("amount")
        _b_src = (_src.get(_b_key) or {}).get("amount")
        _o_got = next((v for k, v in _by.items() if k.startswith("其他项目费")), None)
        _b_got = next((v for k, v in _by.items() if k.startswith("单价措施费")), None)
        # 缺源时 rows 里会是 None（B1 缺 → C/I/K/M 全 null），不能直接 float()
        _noneish = lambda v: v is None or v == "None" or v == ""
        _parts = [float(v) for k, v in _by.items()
                  if not k.startswith("工程总造价") and not _noneish(v)]
        _tot = next((float(v) for k, v in _by.items()
                     if k.startswith("工程总造价") and not _noneish(v)), None)

        def _ident(_key, _row):
            """把 project_summary 的一行说清：标签、seq、源行号、源值（None → 视为 0 并标空）。"""
            return ("project_summary「%s」(seq=%s src_row=%s) 源值 %s%s"
                    % (_key, (_row or {}).get("seq"), (_row or {}).get("src_row"),
                       "None→按契约视为 0.00" if (_row or {}).get("amount") is None
                       else (_row or {}).get("amount"), ""))

        print("  quota 现算：其他项目费 %s（源 %s）｜单价措施费 %s（源 %s）｜Σ费用行 %s vs 总造价 %s"
              % (_o_got, _o_src, _b_got, _b_src,
                 round(sum(_parts), 2) if _parts else None, _tot))
        # 「不出数」是对的：口径未判定 / 无源时，引擎只写 total=None、不写费用行。
        # 判据必须把这两种情形分开：**不出数** 通过（并写明原因）；**出了数就必须有源可复算**。
        _no_total = (_last is None) or _noneish(_last[0]) or _tot is None or not _by \
            or any(_noneish(v) for k, v in _by.items())
        if _no_total:
            _why = "fee_result 无 total 行" if _last is None else "total=None / 无费用行"
            if ("TOTAL_UNVERIFIED" not in _out) and ("FEE_RESULT=SKIP" not in _out):
                print("MAKE_RELEASE=FAIL 不出数但也没说明原因（既无 total，也无 TOTAL_UNVERIFIED/SKIP 标记）")
                print("    fee 输出尾部：%s" % (_out[-400:].replace("\n", " ") or "（空）"))
                return 1
            print("  total 判据：本工程%s → 正确地不出数（%s）"
                  % (_why, "TOTAL_UNVERIFIED" if "TOTAL_UNVERIFIED" in _out else "FEE_RESULT=SKIP"))
            _bad = []
        else:
            _bad = []
            if _o_got != "%.2f" % float(_o_src or 0):
                _bad.append("其他项目费 费用行=%s ≠ %.2f；违反 %s"
                            % (_o_got, float(_o_src or 0), _ident(_o_key, _src.get(_o_key))))
            if _b_got != "%.2f" % float(_b_src or 0):
                _d = round(float(_b_got or 0) - float(_b_src or 0), 2)
                _d2 = (round(float(_m_sum or 0) - float(_m_total[0] or 0), 2) if _m_total else None)
                _hint = ""
                for _cand, _why2 in ((_d, "费用行与源值之差"),
                                     (_d2, "measure_item Σ 与措施项目合计之差")):
                    if not _cand:
                        continue
                    for _l2, _q2, _r2, _a2 in _all_sum:
                        if abs(abs(float(_a2)) - abs(_cand)) <= 0.01:
                            _hint = ("；%s %.2f 恰等于 project_summary「%s」(seq=%s src_row=%s)=%s"
                                     " —— 疑似重复计入" % (_why2, _cand, _l2, _q2, _r2, _a2))
                            break
                    if _hint:
                        break
                _bad.append("单价措施费 费用行=%s ≠ %.2f；违反 %s（措施项目合计 %s；measure_item Σ=%s，"
                            "明细不得替代汇总金额）%s"
                            % (_b_got, float(_b_src or 0), _ident(_b_key, _src.get(_b_key)),
                               _m_total[0] if _m_total else None, _m_sum, _hint))
            if _tot is None or not _parts or abs(sum(_parts) - _tot) > 0.01:
                _bad.append("总造价 费用行=%s ≠ Σ 各费用行 %s（total 不可由 rows 复算）"
                            % (_tot, round(sum(_parts), 2) if _parts else None))
        if _bad:
            print("MAKE_RELEASE=FAIL total 含常量或不可复算（逐行可定位）：")
            for _x in _bad:
                print("    · %s" % _x)
            return 1
        print("  total 判据：各费用行 == 工程源值，且总造价可由 rows 复算")
    except Exception as _e:
        print("MAKE_RELEASE=FAIL total 判据跑不起来：%s" % _e)
        return 1
    finally:
        shutil.rmtree(_probe, ignore_errors=True)

    # 作废值残留：在**打包时**判（此刻源码树与规则源都在本地），包内不再重复判一遍。
    # 这样发布包不必带 tools\real\check_deprecated_values.py，也不会因为"规则源不在包内"变成永远 INCOMPLETE；
    # 反过来，若这里判残留在先、包内再判一次，就成了"两套门禁各自绿"——正是要消灭的形态。
    import importlib.util as _ilu
    _scanner = os.path.join(ROOT, "tools", "real", "check_deprecated_values.py")
    if not os.path.isfile(_scanner):
        print("MAKE_RELEASE=FAIL 缺规则源 tools\\real\\check_deprecated_values.py，作废值残留判不了")
        return 1
    _spec = _ilu.spec_from_file_location("depscan_pack", _scanner)
    _mod = _ilu.module_from_spec(_spec)
    _spec.loader.exec_module(_mod)
    _cur, _miss, _doc = _mod.load_current()
    _hits, _arch, _dated, _drop = _mod.scan([dst], _cur, ws=ROOT)
    print("  作废值残留（打包时判）：残留 %d 行 / 归档放行 %d / 带日期 %d / 锚点缺 %s"
          % (len(_hits), len(_arch), len(_dated), ",".join(_miss) or "无"))
    if _hits:
        _w = {}
        for _h in _hits:
            _w[_h["文件"]] = _w.get(_h["文件"], 0) + 1
        print("MAKE_RELEASE=FAIL 包内作废口径残留 %d 行：%s"
              % (len(_hits), ", ".join("%s×%d" % (k, v) for k, v in
                                       sorted(_w.items(), key=lambda kv: -kv[1])[:5])))
        return 1
    # ---- 包内不得出现「无 project_summary 支撑的总造价」（Chief 2026-11-16 裁决）----
    # 两段判据：
    #   ① 值：三个已判定为编造的 total 字面量，包内任何文本件出现即 FAIL
    #   ② 结构：包内每个 project.db —— 有 fee_result.total 却没有 project_summary（或空表）→ FAIL
    # 为什么要有②：报表门禁 176/143/18 全绿而编造值在件里，因为它们判结构不判**来源**。
    _BANNED_TOTALS = ("140092.10", "140054.42", "62399.63")  # 作废值·编造 total 反例，包内出现即 FAIL
    _val_hits = []
    for _r, _ds, _fs in os.walk(dst):
        for _f in _fs:
            if _f.lower().endswith((".pyc", ".pyo", ".db", ".sqlite", ".zip", ".png",
                                    ".pdf", ".ods", ".odt", ".fodt", ".xlsx")):
                continue
            _p = os.path.join(_r, _f)
            try:
                if os.path.getsize(_p) > 8 * 1024 * 1024:
                    continue
                with io.open(_p, encoding="utf-8", errors="ignore") as _fh:
                    _txt = _fh.read()
            except OSError:
                continue
            for _v in _BANNED_TOTALS:
                if _v in _txt:
                    _val_hits.append("%s:%s" % (os.path.relpath(_p, dst), _v))
    print("  编造 total 字面量（包内）：%d 处 %s"
          % (len(_val_hits), ("；".join(_val_hits[:5])) if _val_hits else "（无）"))

    # 结构判据：总造价必须有 project_summary 支撑
    _struct_bad, _struct_ok = [], 0
    for _r, _ds, _fs in os.walk(dst):
        for _f in _fs:
            if _f != "project.db":
                continue
            _p = os.path.join(_r, _f)
            try:
                _c = sqlite3.connect("file:%s?mode=ro" % _p.replace("\\", "/"), uri=True)
                _tabs = {x[0] for x in _c.execute(
                    "select name from sqlite_master where type='table'")}
                _has_total = False
                if "fee_result" in _tabs:
                    _row = _c.execute("select count(*) from fee_result "
                                      "where total is not null").fetchone()
                    _has_total = bool(_row and _row[0])
                _n_sum = 0
                if "project_summary" in _tabs:
                    _n_sum = _c.execute("select count(*) from project_summary").fetchone()[0]
                # None 不许被 str() 成 'None' 落库：total 列必须是数值型或真 NULL；
                # payload 里也不许出现字符串 "None"（同一形态今天已出三次：引擎 total、文书 payload_of、界面 B）
                _n_none_total = 0
                _n_none_payload = 0
                if "fee_result" in _tabs:
                    _n_none_total = _c.execute(
                        "select count(*) from fee_result where typeof(total)='text'").fetchone()[0]
                    _c.execute("pragma table_info(fee_result)")
                    _n_none_payload = _c.execute(
                        "select count(*) from fee_result where payload like '%\"None\"%'").fetchone()[0]
                _c.close()
            except Exception as _e:
                _struct_bad.append("%s 读不了：%s" % (os.path.relpath(_p, dst), _e))
                continue
            if _has_total and not _n_sum:
                _struct_bad.append("%s 有 fee_result.total 但 project_summary %s"
                                   % (os.path.relpath(_p, dst),
                                      "缺表" if "project_summary" not in _tabs else "为空"))
            else:
                _struct_ok += 1
            if _n_none_total or _n_none_payload:
                _struct_bad.append("%s 出现 None 字样：total 为 text 的 %d 行 / payload 含 \"None\" 的 %d 行"
                                   % (os.path.relpath(_p, dst), _n_none_total, _n_none_payload))
    print("  总造价来源自证（包内 project.db）：合格 %d 个 / 无源 %d 个 %s"
          % (_struct_ok, len(_struct_bad), ("；".join(_struct_bad[:3])) if _struct_bad else ""))
    if _val_hits or _struct_bad:
        print("MAKE_RELEASE=FAIL 包内出现无 project_summary 支撑的总造价：见上两行")
        return 1

    # ---- 活代码不得引用演示常量：**复用**测试的判据，不再自己 grep ----
    # 原来这里按整行子串匹配，于是 `cli.py:528` 那条注释（"禁止回落 …OTHER_ITEMS…"）
    # 让门禁永远红——判据误报，不是代码没改。两份口径不同的扫描器会互相打架，
    # 而且要逼大家把说明改成暗号。唯一口径：tools\qa\const_source_gate.py（只看引号外代码 + 白名单）。
    _cs_path = os.path.join(ROOT, "tools", "qa", "const_source_gate.py")
    if not os.path.isfile(_cs_path):
        print("MAKE_RELEASE=FAIL 缺判据 tools\\qa\\const_source_gate.py，演示常量扫不了")
        return 1
    _cs_spec = _ilu.spec_from_file_location("const_source_gate_pack", _cs_path)
    _cs = _ilu.module_from_spec(_cs_spec)
    _cs_spec.loader.exec_module(_cs)
    _cs_hits, _cs_ok, _cs_n = _cs.scan([dst])
    print("  活代码引用演示常量（复用 qa/const_source_gate）：命中 %d 处 / 允许位 %d 处 / 扫描 %d 个 .py"
          % (len(_cs_hits), len(_cs_ok), _cs_n))
    if _cs_n == 0:
        print("MAKE_RELEASE=FAIL 常量判据一个文件都没扫到（允许位也为空）—— 判据漏扫，视为失败")
        return 1
    if _cs_hits:
        for _h in _cs_hits[:6]:
            print("    · %s:%d  %s" % (_h["file"], _h["line"], _h["pat"]))
        print("MAKE_RELEASE=FAIL 出件路径仍读演示常量：金额必须追到 project_summary，"
              "追不到写「?」，不写数字")
        return 1

    print("MAKE_RELEASE=PASS")
    return 0


def verify_staged_package(dst, skip_import_gate=False):
    """在切换前依次核验包内清单与导入闭包；预检不得改写已生成清单的 stage。

    `skip_import_gate=True` 只给「字节不变」类用例用：那类用例构造的是最小 stage 树，
    本来就没有 v1 必需资产，跑导入门禁必然 rc=1，会掩盖它真正要验的东西（预检是否改写 stage）。
    正式构建一律走默认值，不跳过。
    """
    commands = [
        [sys.executable, os.path.join(dst, "verify_package.py")],
    ]
    if not skip_import_gate:
        commands.append(
            [sys.executable, os.path.join(ROOT, "tools", "qa", "package_import_gate.py"),
             "--pkg", dst])
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    for command in commands:
        result = subprocess.run(command, capture_output=True, timeout=900, env=env)
        output = ((result.stdout or b"").decode("utf-8", "replace")
                  + (result.stderr or b"").decode("utf-8", "replace"))
        if output:
            print(output, end="" if output.endswith("\n") else "\n")
        if result.returncode:
            print("MAKE_RELEASE=FAIL stage 预检失败（rc=%d）：%s"
                  % (result.returncode, " ".join(command)))
            return result.returncode
    print("  stage 预检：verify_package + package_import_gate 均通过")
    return 0


def _transaction_path(target, kind):
    """stage/backup 必须是 target 的同级同盘路径，名字带 pid 与单调时间戳。"""
    return os.path.join(
        os.path.dirname(target),
        "%s.%s.%d.%d" % (os.path.basename(target), kind, os.getpid(), time.time_ns()),
    )


def activate_package(stage, target):
    """同盘 rename 激活；第二步失败时恢复旧包，恢复失败则保留并报告 backup。"""
    backup = None
    try:
        if os.path.exists(target):
            backup = _transaction_path(target, "backup")
            os.replace(target, backup)
    except (Exception, SystemExit) as exc:
        print("MAKE_RELEASE=FAIL activate 备份旧 release 失败：%s: %s"
              % (type(exc).__name__, exc))
        if backup and os.path.exists(backup) and not os.path.exists(target):
            try:
                os.replace(backup, target)
            except (Exception, SystemExit) as restore_exc:
                print("MAKE_RELEASE=FAIL activate 恢复旧 release 也失败：%s: %s"
                      % (type(restore_exc).__name__, restore_exc))
                print("BACKUP=%s" % backup)
        return 1

    try:
        os.replace(stage, target)
    except (Exception, SystemExit) as exc:
        print("MAKE_RELEASE=FAIL activate stage → target 失败：%s: %s"
              % (type(exc).__name__, exc))
        if backup:
            try:
                os.replace(backup, target)
            except (Exception, SystemExit) as restore_exc:
                print("MAKE_RELEASE=FAIL activate 恢复旧 release 也失败：%s: %s"
                      % (type(restore_exc).__name__, restore_exc))
                print("BACKUP=%s（恢复失败，必须保留并由控制器处理）" % backup)
        return 1

    print("RELEASE_ACTIVATED=%s" % target)
    if backup:
        print("BACKUP=%s（本轮验收完成前不得删除）" % backup)
    return 0


def main():
    """源预检 → 同盘 stage 构建/预检 → 原子切换；失败不删除旧 release。"""
    # Task 2 契约：缺源仍以 SystemExit 拒绝，且发生在创建 stage 之前。
    required_sources = list(REQUIRED_ASSET_SOURCES.values())
    sources = list(dict.fromkeys([src for src, _dst in FILES] + required_sources))
    missing_sources = [src for src in sources if not os.path.isfile(os.path.join(ROOT, src))]
    if missing_sources:
        raise SystemExit("缺源文件，拒绝构建缺资产发布包：%s" % "、".join(missing_sources))

    target = os.path.abspath(REL)
    stage = _transaction_path(target, "staging")
    try:
        os.makedirs(os.path.dirname(target), exist_ok=True)
        os.makedirs(stage)
    except (Exception, SystemExit) as exc:
        print("MAKE_RELEASE=FAIL 创建 stage 失败：%s: %s" % (type(exc).__name__, exc))
        return 1

    try:
        try:
            rc = build_package(stage)
        except (Exception, SystemExit) as exc:
            print("MAKE_RELEASE=FAIL build 异常：%s: %s" % (type(exc).__name__, exc))
            return 1
        if rc:
            print("MAKE_RELEASE=FAIL build rc=%d；旧 release 未改动" % rc)
            return 1

        try:
            rc = verify_staged_package(stage)
        except (Exception, SystemExit) as exc:
            print("MAKE_RELEASE=FAIL verify 异常：%s: %s" % (type(exc).__name__, exc))
            return 1
        if rc:
            print("MAKE_RELEASE=FAIL verify rc=%d；旧 release 未改动" % rc)
            return 1

        try:
            rc = activate_package(stage, target)
        except (Exception, SystemExit) as exc:
            print("MAKE_RELEASE=FAIL activate 异常：%s: %s" % (type(exc).__name__, exc))
            return 1
        if rc:
            print("MAKE_RELEASE=FAIL activate rc=%d；请检查旧 release 与上方 BACKUP 路径" % rc)
            return 1
        return 0
    finally:
        # 只清理本次 stage：成功后它已 rename 为 target；失败时旧 release/backup 不动。
        if os.path.isdir(stage):
            shutil.rmtree(stage, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
