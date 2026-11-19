# 计价工作台（Web）使用说明

## 一、启动

```bat
cd /d D:\\dsh\\计价软件
D:\\工作\\audit\\.venv\\Scripts\\python.exe -m uvicorn app.main:app --port 8099
```

浏览器打开 `http://127.0.0.1:8099/`。

## 二、界面与操作

| 区域/按钮 | 作用 |
|---|---|
| 左栏「工程」 | 列出 `out/*/project.db`（隐藏 `_` 开头的测试夹具） |
| 「导入清单」 | 选 .xlsx 或 GBQ4 导出的 .xls → 自动建工程并**试算**（未组价不出总造价） |
| 中栏 清单 | 点行 → 右栏显示该清单的组价方案 |
| 右栏 组价方案 | 每方案含来源书、子目、含量、基价、直接费、置信度；无方案提示"可参考相似清单" |
| 右栏 体检 | 规则号 + 清单编码 + 说明（C1 编码/C3 特征/C4 单位/C5 工程量/C7 专业/V1 离散/V3 集中度） |
| 「取费追溯」 | 显示 基数 × 费率 = 金额，底部校验 Σ组成=总造价 |
| 「一键计价导出」 | 取费 + 导出包（清单/方案/体检/取费依据）+ 转 ods/pdf |
| 「一键导出」 | 只出 xlsx |
| `/audit` | 选送审/审定两版 → 逐条审减 + 校验 + 导出审减表 xlsx |

## 三、接口（供脚本/后续前端复用）

```
GET  /api/projects                        工程列表
POST /api/import                          multipart: file, name
GET  /api/projects/{id}/bills             清单
GET  /api/projects/{id}/plans?code=       组价方案
GET  /api/projects/{id}/check             清单体检
GET  /api/projects/{id}/fee-trace         取费追溯
POST /api/projects/{id}/export            导出包 xlsx
POST /api/projects/{id}/pipeline?formats=xlsx,ods,pdf
GET  /api/audit?send=&audit=              审减对比
POST /api/audit/export?send=&audit=       审减表 xlsx
GET  /audit                               审减对比页面
```

## 四、口径红线（与 CLI 一致）

1. 未组价 / 缺定额 / 费率缺源 → **不出总造价**，界面标原因；
2. 2017 只做基价法（人材机齐全 5.8%）；
3. 2024 一律「待核实」；
4. 组价方案并列展示，不自动选"最优"。
