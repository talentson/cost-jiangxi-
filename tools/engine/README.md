# tools\engine —— 计价引擎 PoC 脚本索引（P0）

全部脚本在本机实测通过，2026-11-07。

| 脚本 | 用途 | 解释器 | 复现命令 |
|---|---|---|---|
| `10_uno_probe.ps1` | **一键**跑完 UNO 往返：起 soffice → 造模板 → 填数导出 XLSX/PDF → openpyxl 回读校验 | PowerShell 5.1 | `powershell -NoProfile -ExecutionPolicy Bypass -File 10_uno_probe.ps1 -Port 2072`，末尾 `P0-1 RESULT: PASS` |
| `lo_uno.py` | UNO 客户端（connect / load ODS 模板 / 填数 / 导出 / terminate），也可 `python lo_uno.py` 直接跑填数 | **LibreOffice 自带 python** `C:\Program Files\LibreOffice\program\python.exe` | `$env:PYTHONUTF8='1'; $env:UNO_PORT='2072'; & 'C:\Program Files\LibreOffice\program\python.exe' lo_uno.py` |
| `11_verify_xlsx.py` | 用 openpyxl 独立回读 XLSX，13 项检查出 PASS/FAIL | venv | `& 'D:\工作\audit\.venv\Scripts\python.exe' 11_verify_xlsx.py` |
| `12_make_template_xlsx.py` | openpyxl 生成报表模板 xlsx（含 `{{锚点}}`、列宽、数字格式） | venv | `& $py 12_make_template_xlsx.py` |
| `20_calc.py` | **计算引擎 PoC**：定额计价 + 清单计价 + 广联达导出结算审核复算，逐步留痕 | venv | `& $py 20_calc.py` → `out\engine\samples_result.json` |
| `13_dump_fee.py` | 把江西 2017 费用定额 xlsx/json 结构化数据 dump 成文本 | venv | `& $py 13_dump_fee.py` |
| `14_look_glodon.py` | 看广联达导出 Excel 的 sheet/表头/行，供字段映射 | venv | `& $py 14_look_glodon.py` |

约定：
- `$py = 'D:\工作\audit\.venv\Scripts\python.exe'`，`$env:PYTHONUTF8='1'`（中文输出必须）。
- **UNO 只有 LibreOffice 自带 python 能用**；venv 能 `import uno` 但首次调用即断桥。`lo_uno.py` 只做客户端，
  服务端必须由 shell 脱离启动（`10_uno_probe.ps1` 已编排）。
- 产物目录：`out\engine\`（计算样例 JSON、费用定额 dump）、`out\engine\lo\`（ODS 模板 / XLSX / PDF / probe_report.json）。

详细结论见 `..\..\01-LibreOffice探活.md`、`..\..\02-计算引擎规格.md`、`..\..\03-对账样例.md`、
`..\..\04-引擎对账与报表链路.md`。

## P1 追加（2026-11-07）

| 脚本 | 用途 | 解释器 |
|---|---|---|
| `20_engine_report.ps1` | **一键**：引擎 JSON → 模板 → UNO 填数 → XLSX+PDF → openpyxl 回读，末尾 `P1 REPORT RESULT: PASS`（`-Port 2080`） | PowerShell |
| `22_make_report_template.py` | 生成报表模板 xlsx（`{{锚点}}`、MAX_ROWS=45、两条 Calc 校验行、A4 打印设置） | venv |
| `23_fill_report.py` | UNO 填数并导出两份报表（定额计价/清单计价），写 `report_result.json` | **自带 python** |
| `24_verify_report.py` | 回读 XLSX 逐行比对引擎金额 + Calc 校验差额 ≈0 + PDF 存在性 | venv |
| `17_check_rates_vs_gld.py` | 费率双源对账（费用定额表 vs 广联达取费程序），出 `out\engine\费率对账_江西2017.json` | venv |
| `15_probe_gld_delivery.py` / `16_probe_fee_programs.py` | 盘点计价数据交付物（取费程序程序清单/程序全文、gld.sqlite 表结构） | venv |
| `engine_params.json` | 参数开关（原 02 §10 的 8 条待核实）；默认值不改金额，改后重跑 `20_calc.py` 出 `params_resolved.json` | — |

一键报表：`powershell -NoProfile -ExecutionPolicy Bypass -File 20_engine_report.ps1 -Port 2080`。
