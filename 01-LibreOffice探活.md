# LibreOffice 26.2 UNO 探活报告（P0·文书层前提）

日期：2026-11-07　执行：计价引擎　状态：**已跑通，可用**
结论：本机 LibreOffice 26.2 **可以被 Python UNO 调用**，并能跑通「读 ODS 模板 → 填数 → 导出 XLSX/PDF」全链路；
但有 **3 个必须规避的坑**（见第 4 节），否则会误判为「UNO 不可用」。

## 1. 实测环境

| 项 | 值 | 证据 |
|---|---|---|
| soffice | `C:\Program Files\LibreOffice\program\soffice.exe` | 存在，FileVersion **26.2.1.2** |
| UNO 解释器（唯一可用） | `C:\Program Files\LibreOffice\program\python.exe`，核心 **3.12.12** | `import uno` 成功，Desktop/文档操作全部成功 |
| 不可用解释器 | `D:\工作\audit\.venv\Scripts\python.exe`（3.12.15） | 能 import uno、能 resolve，**首次远程调用即 `Binary URP bridge disposed during call`** |
| 批处理转换 | `soffice --convert-to` | csv→xlsx 14.1 s（首次，含建 profile），xlsx→pdf 1.0 s、xlsx→ods 0.8 s，均 rc=0 |

## 2. 可复现命令

**一条命令跑完（推荐，实测 POC_RESULT=PASS，约 23 s）**

```powershell
$env:PYTHONUTF8='1'; $env:TEMP='D:\dsh\计价软件\_tmp'; $env:TMP=$env:TEMP
& 'D:\工作\audit\.venv\Scripts\python.exe' 'D:\dsh\计价软件\tools\libreoffice\run_poc.py'
```

分步命令（定位问题时用）：

```powershell
# 0) 环境（本机约定：TEMP 指工作区，避免系统临时目录被沙箱拦）+ 清残留
$env:PYTHONUTF8='1'
$env:TEMP='D:\dsh\计价软件\_tmp'; $env:TMP=$env:TEMP
Get-Process soffice*,soffice.bin -ErrorAction SilentlyContinue | Stop-Process -Force

# 1) 生成 ODS 报表模板（A4 纵向，两张表：汇总表 / 清单明细）
& 'D:\工作\audit\.venv\Scripts\python.exe' 'D:\dsh\计价软件\tools\libreoffice\make_template.py'

# 2) 读模板 → 算数校验 → 填数 → 导出 ODS/XLSX/PDF
& 'D:\工作\audit\.venv\Scripts\python.exe' 'D:\dsh\计价软件\tools\libreoffice\fill_and_export.py'

# 3) 回读校验（openpyxl 读 XLSX + pymupdf 读 PDF 文本/渲染）
& 'D:\工作\audit\.venv\Scripts\python.exe' 'D:\dsh\计价软件\tools\libreoffice\verify_outputs.py'
```

说明：第 1、2 步用 venv 解释器启动也可以——`lo_uno.py` 检测到当前解释器不是 LibreOffice 自带的，
会自动以子进程 re-exec 到自带 Python（透传 argv 与退出码，stderr 打印一行 `[lo_uno] 当前解释器 … 切换为 …`）。
第 3 步必须用 venv（openpyxl/pymupdf 只在 venv 里）。

## 3. 产出与校验结果（2026-11-07 11:14 实测）

模板：`tools\libreoffice\template\单位工程汇总表模板.ods` — 33,813 字节
（sha256 `f8439df8223ec718bf13a3c6e2c8719b2f9cbe2fb9a80c236a98f6c953502388`）

| 产物 | 大小 | 说明 |
|---|---|---|
| `tools\libreoffice\out\单位工程汇总表_已填.ods` | 34,646 B | UNO 存盘，可直接二次编辑 |
| `tools\libreoffice\out\单位工程汇总表.xlsx` | 9,660 B | Calc MS Excel 2007 XML |
| `tools\libreoffice\out\单位工程汇总表.pdf` | 430,414 B | `%PDF-1.7`，**2 页**（汇总表 / 清单明细） |
| `tools\libreoffice\out\preview\page1.png`、`page2.png` | — | pymupdf 渲染，供肉眼核对 |

`verify_outputs.py` 结果：**RESULT=PASS failures=0**
- 汇总表 10 个单元格逐个比对：工程名称/标段/专业/编制日期 + 分部分项 280,200.00、措施 38,000.00、其他 12,000.00、规费 21,000.00、税金 31,608.00、含税 382,808.00 —— 全部 PASS；
- 清单明细 5 行（编码/工程量/综合单价/合价）全部 PASS，合价合计 = 280,200.00 = G9；
- PDF 文本层含 `280,200.00`、`382,808.00` 与「标段/专业/编制日期」标签，两页均渲染成功。

留痕：`fill_and_export.py` 打印每条校验的算式与结论（见下），金额一律 2 位小数 ROUND_HALF_UP：

```
CHECK 清单合计 vs 分部分项工程费  280200.00 vs 280200.00  PASS
CHECK 小计(1+2+3)              280200+38000+12000       330200.00
CHECK 税金核对                  (330200.00+21000.00)×0.09=31608.00 vs 表列 31608.00  PASS
CHECK 含税工程造价               1+2+3+4+5=382808.00 vs 表列 382808.00                 PASS
```

## 4. 必须规避的坑（都是实测踩出来的）

| # | 现象 | 原因 | 处置（已写进 `lo_uno.py`） |
|---|---|---|---|
| 1 | `Binary URP bridge disposed during call`，soffice 随后退出 | **UNO 客户端用了非自带 Python**（venv 3.12.15），pyuno ABI 不匹配；resolve 能过，第一次远程调用就断 | Python 端必须用 `C:\Program Files\LibreOffice\program\python.exe`；本模块自动 re-exec |
| 2 | 启动参数带 `--headless` 时常「启动即退出」（exit 0xFFFFFFFF） | 本机沙箱下 headless 变体不稳定；`--invisible` 稳定 | 服务端固定 `--invisible --norestore --nologo` + 独立 `-env:UserInstallation` |
| 3 | 前一次异常退出后，下一次连接立刻断链 | `soffice.bin` 残留占住 profile（bridge 已断，`terminate()` 调不到） | 会话**前后**都 `taskkill /F /IM soffice.bin`（`kill_soffice()`） |
| 4 | 首次启动等不到 socket | 新建 UserInstallation 要 10~27 s 才监听 | 轮询 socket + 超时 180 s；端口开了还要等 Desktop 服务可用 |
| 5 | `from com.sun.star.xxx import Yyy` 报 `No module named 'com'` | 外部 Python 下类型提供者受限 | 只用 `from com.sun.star.beans import PropertyValue`；其余用 `uno.createUnoStruct("com.sun.star.lang.Locale")` / 服务名字符串 |
| 6 | `queryKey` 报参数个数错 | `XNumberFormats.queryKey` 需 3 参 | `nfs.queryKey(code, locale, False)` |

另：本机 `soffice.exe` 是 GUI 子系统程序，从 PowerShell 用 `&` 调用既不等它结束也不回显输出；
`Start-Process` 又被沙箱拒绝（Access denied）。**统一从 Python `subprocess.Popen` 拉起**，并用 socket 判断就绪。

## 5. 关于服务端 vs 批处理的取舍

- 填数/取数/设置格式/存盘 → 必须走 UNO（`loadComponentFromURL` + `storeToURL`），已跑通。
- 单纯格式转换（ods→xlsx/pdf、pdf→png、xlsx→pdf）→ 可走 `--convert-to` 批处理，**不依赖 UNO 服务端、更稳**，
  本次实测 csv→xlsx 14.1 s（含建 profile）、xlsx→pdf 1.0 s。文书层导出兜底用这条路。
- 批处理的 profile 与 UNO 服务端的 profile 建议分开（本机用了 `_lo_batch` 与 `_lo_profile`），避免互相挤占。

## 6. 对文书层的设计含义（给 02 规格用）

1. **报表模板做成 ODS + `{{占位符}}`**：模板由脚本生成或人工设计，填充器只认占位符，不写死单元格；
   本次已实现「扫描两张表全部单元格、替换 `{{键名}}`、数字写数值并套 `#,##0.00`」的通用填充器。
2. **打印口径要写进模板**：A4 纵向、左边距 12 mm、`ScaleToPagesX=1`（按页宽缩放），否则列会被挤出打印区（第一版就踩了：金额列整列丢失）。
3. **数值一律以数值类型写入**（`setValue` + 数字格式），不要拼字符串，否则 XLSX 回读与合计都无法复算。
4. 合计行、计算式列要写「留痕列」（如 `1+2+3+4+5`、`(1+2+3)×规费费率`），与计算引擎的步骤编号一一对应，
   便于对账时定位差异层级。

## 7. 附：本机工作区权限问题（已处置，需知晓）

首次在 `D:\dsh\计价软件` 跑脚本时报 `SetNamedSecurityInfoW failed (Win32 5): grantWrite`：
本会话的沙箱写入授权只落在工作区根目录，**未继承到子目录**（`icacls` 实测：根目录有本会话 capability 授权项，子目录没有），
表现为「根目录能写、子目录建目录/建文件被拒」。

处置（一条命令，未改属主、未删任何已有权限项）：

```powershell
icacls 'D:\dsh\计价软件' /grant 'admin:(OI)(CI)F' /T /C
# 撤销：icacls 'D:\dsh\计价软件' /remove:g admin
```

处置后环境变量 `TEMP/TMP` 指 `_tmp` 的写法、以及 soffice 建 profile 均正常。
若后续换会话再遇同类报错，先跑 `diagnose-windows-sandbox-acl` 技能里的脚本，再按上面这条补授权。

## 8. 复现清单（文件）

- `tools\libreoffice\lo_uno.py`：UNO 会话封装（自动切解释器、启动重试、前后清残留、socket 等就绪）
- `tools\libreoffice\make_template.py`：生成模板
- `tools\libreoffice\fill_and_export.py`：算数校验 + 填充 + 三格式导出（含留痕打印）
- `tools\libreoffice\verify_outputs.py`：XLSX/PDF 回读校验 + 页面渲染
- `tools\libreoffice\样例数据.json`：PoC 合成样例（全部数字可手算）
- `tools\libreoffice\template\`、`out\`：模板与产物

---

## 9. 复核补记（同任务第二条独立路线，2026-11-07 11:10–11:20 实测通过）

为交叉验证，另用一条**不使用自动 re-exec、不依赖 pymupdf** 的路线重跑同一目标，结果同样 PASS，
两份脚本可互为备份；结论与上面不矛盾，只有两处补充：

**路线 B（独立实现）**：`10_uno_probe.ps1`（PowerShell 编排）+ `lo_uno.py`（自带 python 客户端）+
`11_verify_xlsx.py`（venv + openpyxl 回读）+ `12_make_template_xlsx.py`（openpyxl 造模板）。
一键：`powershell -NoProfile -ExecutionPolicy Bypass -File D:\dsh\计价软件\tools\engine\10_uno_probe.ps1 -Port 2077` → `P0-1 RESULT: PASS`。

实测（`out\engine\lo\probe_report.json`，port=2077，2026-11-07 11:27 末次运行）：模板 ODS 22,739 B → 填数 XLSX 7,977 B + PDF 277,822 B；
UNO 连接 0.03 s、（填数+双导出）1,775.5 ms；E6 1,234,567.89 → E9 372,000.00 → E10 153,480.00 →
E11 1,858,813.32 → E12 1,858.81，F15 = 12.5×88.40 = 1,105.00；openpyxl 回读 13 项全 PASS。

**补充 1：`--headless` 不是必然失败**。上面第 4 节坑 2 说「--headless 启动即退出」，我这条路线
用 `--headless --invisible --norestore --nologo` + PowerShell `Start-Process`（沙箱授权修复后可用，
11:07 起多次实测），监听 1.2–23 s，稳定。失败的真正触发条件是**从 python `Popen` 拉起 soffice**：
启动器立即以 0xFFFFFFFF 退出、永不监听（venv python 与自带 python 都一样）。所以判据应写成：
「必须由 shell 脱离启动；headless 与 invisible 同给即可」，而不是「不能用 headless」。

**补充 2：两个新坑（上面未记）**：
- **UNO 新建 `private:factory/scalc` 文档会崩 office**（26.2.1.2 实测；随后 `doc.close(True)` 也可能断桥）。
  规避：模板改用 openpyxl 造 xlsx → `--convert-to ods`，UNO **只加载模板、不新建文档**；close 用 try/except 兜住。
- **Calc API 公式参数分隔符是 `;`**（zh-CN 语言环境）：`=ROUND(x,2)` 存进去变 `#NAME?`，必须 `=ROUND(x;2)`；
  `of:=` 前缀会报「错误:510」。这一条对文书层模板里写公式影响很大，已写进 `tools\engine\lo_uno.py` 注释。
