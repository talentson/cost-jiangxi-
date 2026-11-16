# 快速上手（quickstart）

> 文件名：`quickstart.md`（Chief 消息里写作 `quicksickstart.md`，以此文件为准）。
> 目标：5 分钟从零跑到「出报表 + 出电子标书」，并跑一次回归。

---

## 0. 环境（已就绪，无需安装）

- Python：`D:\工作\audit\.venv\Scripts\python.exe`（已装 openpyxl/pandas/pymupdf/lxml）
- LibreOffice 26.2：`C:\Program Files\LibreOffice\program\soffice.exe`（UNO 由引擎自带封装调用）
- 每次开新终端先设：

```powershell
$env:PYTHONUTF8='1'; $env:TEMP='D:\dsh\计价软件\_tmp'; $env:TMP=$env:TEMP
$py='D:\工作\audit\.venv\Scripts\python.exe'
$cli='D:\dsh\计价软件\tools\cli.py'
```

## 1. 一条命令回归（推荐先跑这个）

```powershell
& $py 'D:\dsh\计价软件\tools\demo_run.py'
```

期望输出（末尾）：

```
DEMO items=10 subitems=11 conversions=6
DEMO total_2013=? total_2024=?        ← 演示工程无 project_summary 汇总行，按契约不出总造价
DEMO caliber_2013=可用 caliber_2024=待核实
DEMO reports=4 xml_bytes=… xml_schema=PASS
DEMO_RESULT=PASS                     ← 退出码 0
```

> **注意：演示工程的 total 现在是 `?`（缺源·不出数），不是某个具体金额。** 组内契约（2026-11-16）
> 规定「总造价必须有 `project_summary` 汇总行支撑」，演示工程里没有这张表，因此引擎只写
> `fee_result.total=NULL` 并印 `FEE_RESULT=TOTAL_UNVERIFIED`，不再用内置常量凑数。
> 想看到真实总造价，用带汇总行的工程（例如 `out\projects\real\白改黑-合盛路`）。

它会在 `out\demo_run_<时间戳>\` 建临时项目，跑 init → import-csv → **confirm-tax** → fee(2024/2013) → report → export-xml。

> ⚠️ **计税确认是人工项**：`confirm-tax` 未做时，`report` 与 `export-xml` 会直接阻断并提示「计税待确认（TAX_UNCONFIRMED）」——计税方式是合同/纳税人属性，文件里推不出来（GBQ4 注释只有「增值税」）。

## 2. 手工六步（自己的项目）

```powershell
$proj='D:\dsh\计价软件\out\my_project'
& $py $cli init       --dir $proj --name "我的工程"
& $py $cli import-csv --dir $proj --csv 'D:\dsh\计价软件\tools\cli_sample\清单与组价样例.csv'
& $py $cli confirm-tax --dir $proj --tax 一般 --basis "合同专用条款第X条：一般计税" --by "编制人"
& $py $cli fee        --dir $proj --regime 2013
& $py $cli report     --dir $proj
& $py $cli export-xml --dir $proj --version V3.5
& $py $cli status     --dir $proj
```

### 2b. 从广联达导出 Excel 导入清单

```powershell
& $py $cli import-boq-xlsx --dir $proj --xlsx 'D:\审计业务\_分析工作\2026-停车场竣工图\_cad_out\审核_20261106\_selftest\广联达导出_合成样例_非真实工程数据.xlsx'
```

自动识别清单表/汇总表/人材机表（不假设固定表头），做三条硬校验：合价=量×单价、合计行=Σ合价、编码合法（12 位或 `01B001` 型）；
脏数据分类留痕：`CODE_ILLEGAL`/`DUP_CODE`/`QTY_NEG` 拒收（进 `import_reject`），`AMOUNT_MISMATCH`/`NO_PRICE` 收下但打标。
实测合成样例：13 行 → **导入 9、WARN 2（合价差 +580.00、单价 0）、拒收 4（11 位/13 位编码、重复编码、负工程量）**；重跑幂等（覆盖原有 9）。


```powershell
$proj='D:\dsh\计价软件\out\my_project'
& $py $cli init       --dir $proj --name "我的工程"
& $py $cli import-csv --dir $proj --csv 'D:\dsh\计价软件\tools\cli_sample\清单与组价样例.csv'
& $py $cli fee        --dir $proj --regime 2013
& $py $cli report     --dir $proj
& $py $cli export-xml --dir $proj --version V3.5
& $py $cli status     --dir $proj
```

产出：
- 报表：`<proj>\out\表-08_分部分项与单价措施.ods/.pdf`、`费用汇总表.ods/.pdf`
- 电子标书：`<proj>\out\电子标书_V3.5.xml`（schema 校验 + 反算差 0.00）

## 3. Web 最小界面（只读 + 点选）

最省事：**双击 `D:\dsh\计价软件\start_web.bat`**（或 `start_web.bat 8766` 换端口），它会设环境、清 soffice、自动开浏览器。

手动起：

```powershell
& $py -m uvicorn app:app --app-dir 'D:\dsh\计价软件\tools\web' --host 127.0.0.1 --port 8765 --log-level warning
# 浏览器 http://127.0.0.1:8765/
& $py 'D:\dsh\计价软件\tools\web\selftest.py'      # 另开一个终端，期望 WEB_SELFTEST=PASS pass=28 fail=0
```

四块：工程（清单/子目/换算/人材机/费用汇总，可切 2013↔2024）、定额换算（输入定额编号→列可用换算→点选预览）、材料价、报表产物。
页面只读：`project.db` 与 `gld.sqlite` 均 `mode=ro`，不落库。

### 3b. 真实工程（白改黑 13 路）

```powershell
& $py 'D:\dsh\计价软件\tools\import\import_real_project.py' --all --project-level
& $py $cli status --dir 'D:\dsh\计价软件\out\projects\real\白改黑-合盛路'
& $py $cli audit-diff --dir 'D:\dsh\计价软件\out\projects\real\白改黑-合盛路'
& $py 'D:\dsh\计价软件\tools\reports\gen_real_audit.py' --all
& $py 'D:\dsh\计价软件\tools\import\selftest_real_project.py'   # 期望 REAL_PROJECT_SELFTEST=PASS pass=70 fail=0
```

### 3c. 2004 真实工程（兴丰和园 5#）与样本登记

```powershell
& $py 'D:\dsh\计价软件\tools\import\import_xls_2004.py'
& $py 'D:\dsh\计价软件\tools\import\import_xls_2004.py' --scan   # 40# 标「待解析」
& $py $cli editlog --dir 'D:\dsh\计价软件\out\projects\real\白改黑-合盛路'
& $py 'D:\dsh\计价软件\tools\web\selftest_edit.py'               # Web 内编辑（组价/换算/撤销/重放）
```

### 3d. 发布包（release）

```powershell
& $py 'D:\dsh\计价软件\tools\make_release.py'        # 打包
& $py 'D:\dsh\计价软件\release\release_selftest.py'  # 验收（中文+空格目录、动态端口、出 PDF）
# 给别人：直接拷 release\ 过去双击 start_web.bat
```

## 4. 口径开关与红线

| 开关 | 命令 | 说明 |
|---|---|---|
| 计税 | `--regime 2013 / 2013j / 2024 / 2024j` | `j` = 简易计税 |
| 2024 口径 | `--regime 2024` | 会打印 **CALIBER_STATUS=待核实**；**不得出审定口径** |
| 电子标书版本 | `--version V3.5 / V4.0` | V3.5 只装 2013 口径；2024 口径项目导出会被拒绝 |

红线：
0. **单价口径**：2017 单价「源自源表·未复算」（copied_from_source），REAL 仅限 2004（基价=Σ消耗量×单价 复算通过）；两者不得混列。
   2024 单位「2013 同码继承 + 待核实」，不参与计算；2024 徽标保持、不出审定件。
1. `out\gld.sqlite` 只读，不重建/不覆盖；派生数据写 `out\gld_derived.sqlite`。
2. 材料价按 `price_status` 且 **`price>0` 才算有价**（池内 3,202 行 `price=0` 却标「有价」→ 引擎按待询价处理）；无价显示「待询价」，不写 0、不进合计。
3. 换算已直连：`conv-list --code <定额编号>` 列可用换算（7,349/7,366 = 99.77%）；仅 17 条未关联规则与多规则叠加顺序需人工确认；无直连显式 `NO_STD_CONV`。
4. 清单→定额组价无官方映射：`import-csv` 的组价列视为已人工确认。

## 5. CSV 格式（import-csv）

```csv
编码,名称,单位,工程量,组价,换算
010101003001,挖沟槽土方,m3,120,DE02:0.01|DE11:0.01,CV-05|CV-07
```

- `组价`：`定额编号:含量`，多子目用 `|`；含量 = 定额单位数 / 清单单位。
- `换算`：换算实例 ID（`CV-01`…），多个用 `|`；不填则无换算。

## 6. 常见问题

| 现象 | 处理 |
|---|---|
| `CALIBER_STATUS=待核实` | 2024 口径未放行，改 `--regime 2013` 出正式件 |
| `WARN 未组价清单` | 该清单没挂定额，先 `add-quota --code <清单> --quota <定额> --content <含量>` |
| 报表没生成 | 先 `fee`，`report` 取最近一次取费结果 |
| XML 导出被拒 | 项目是 2024 口径；V3.5 只装 2013 |
| UNO 相关报错 | 先 `Get-Process soffice*,soffice.bin | Stop-Process -Force` 再重跑 |
| Web 页面打不开 | 服务是否在跑（`Invoke-RestMethod http://127.0.0.1:8765/api/health`）；或直接双击 `start_web.bat`（端口被占就 `start_web.bat 8766`） |
| `FEE_RESULT=SKIP`（退出码 2） | 全部清单未组价：先 `add-quota` 或 `import-csv` 的组价列补齐；此时不出总造价是正确行为 |
| `IMPORT_RESULT=FAIL（无可导入行）` | xlsx 里没有识别到清单表，或全部行被拒（看 `out\import_boq_xlsx.json` 的 rows 分类） |
