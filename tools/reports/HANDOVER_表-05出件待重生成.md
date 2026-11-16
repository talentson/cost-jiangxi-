# 交接说明：表-05 出件待按新抬头重生成（模板侧已完成，出件侧归引擎）

> **2026-11-16 17:43:49 已收口，本文只作留痕，不要再按它派工。**
> 收口方式：新增 `tools\reports\fill_t05_header.py`（唯一填数器，四源现读），
> `gen_caliber_reports.write_table` 对 `表-05` 走它、`verify_templates.py` 改为比填数器现值。
> 实测：`TEMPLATE_VERIFY_RESULT=PASS pass=210 fail=0 warn=0`（原 pass=200 warn=3）。
> 口径：抬头缺源不降出件级别，见 `06-使用与界面.md` §18。

日期：2026-11-12　出方：计价文书　收方：计价引擎

## 1. 这条 warn 是什么

`tools\reports\verify_templates.py` 现在报：

```
TEMPLATE_VERIFY_RESULT=PASS pass=173 fail=0 warn=2
  2013 表-05  出件尚未带抬头/表尾 9 条（重生成出件后转 PASS）   WARN
  2024 表-05  出件尚未带抬头/表尾 9 条（重生成出件后转 PASS）   WARN
```

`fail=0`：模板本身合规（抬头 6 行 + 表尾 3 句逐字、顺序、位置全部 PASS）。
两条 warn 只说明**出件还是旧结构**——不是模板问题，也不是门禁问题。

## 2. warn 指向的两份产物（4 个文件）

| 口径 | 出件 | 当前状态 |
|---|---|---|
| 2013 | `out\reports\caliber\2013\表-05_2013.ods`、`表-05_2013.pdf` | 2026-11-11 11:07 版，列头直接从第 3 行开始，无抬头/表尾 |
| 2024 | `out\reports\caliber\2024\表-05_2024.ods`、`表-05_2024.pdf` | 同上；2024 结构化件，金额列本就「待核实」 |

「9 条」= 抬头 6 行 + 表尾 3 句。

## 3. 处理方式（引擎侧，终值到了再跑一次）

```powershell
$py='D:\工作\audit\.venv\Scripts\python.exe'; $env:PYTHONUTF8='1'
& $py D:\dsh\计价软件\tools\reports\gen_caliber_reports.py     # 重出 18 份双口径出件 + 4 套文书
& $py D:\dsh\计价软件\tools\reports\verify_caliber.py           # 出件门禁应仍 PASS 143/0
& $py D:\dsh\计价软件\tools\reports\verify_templates.py         # 应转 warn=0
```

预期：重出后 `verify_templates.py` → `PASS ... warn=0`；`verify_caliber.py` → `PASS 143/0`
（payload sha 以当次为准）。

## 4. 出件侧不要做的事

- **不要手改出件 ODS/PDF**：金额与文本必须来自引擎同一次产出的 `caliber_data.json`。
- **不要为消除 warn 改模板**：模板已定稿（抬头 6 行 + 表尾 3 句，第 6 行「未匹配 58 + 5 条已命中被闸拦下单列、
  五档合计 63」与事实表 2.4 一致）。
- 重出时不要 kill 别人的 soffice：`gen_caliber_reports.py` 已用「每轮独立 profile + `kill_existing=False`」。

## 5. 模板侧现状（无需再动）

| 文件 | 状态 |
|---|---|
| `tools\reports\template\caliber\表-05_2013.ods` / `表-05_2024.ods` | 抬头 6 行 + 表尾 3 句，已过门禁 |
| `tools\reports\template\表-05_主要材料及价差模板.ods` | 同上（单口径老链，`--templates-only 表-05` 生成） |
| `tools\reports\caliber_profile.py` | `HEADER_LINES` / `FOOT_LINES` 为唯一事实源 |
| `tools\reports\chk_t05_columns.py` | 列宽串列自查，判据见 `06-使用与界面.md` §15.4.1 |
