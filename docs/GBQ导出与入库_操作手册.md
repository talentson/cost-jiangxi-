# GBQ4 → 表-09 → 参考库 操作手册（2026-11-21 定稿）

## 一、三条命令

```bash
# 1) 单本（约 3 分钟）
bash tools/gbq_export_one.sh "out/gbq4_export/_src/XXX.GBQ4" "D:/dsh/计价软件/samples/导出/all/XXX"

# 2) 全部（逐本，失败继续，日志 _tmp/export_all.log）
bash tools/gbq_export_all.sh

# 3) 入库 + 覆盖率 + 质量体检
python tools/engine/ingest_table09_dir.py samples/导出/all
python tools/engine/measure_coverage.py
python tools/engine/ref_quality.py
```

## 二、为什么这么设计（踩过的坑）

| 现象 | 真因 | 解法 |
|---|---|---|
| 脚本退出后 GBQ4 也没了 | 子进程随父进程被回收 | `Start-Process` 或 DETACHED 启动 |
| 「报表」按钮找不到 | 主窗未最大化，按钮在可视区外 | 先 `SW_MAXIMIZE` |
| 表-09 树里没有 | 「投标方」节点未展开 | **双击节点文字**（expand/点三角无效） |
| 导出对话框按钮点不中 | 按坐标猜必偏 | 用 UIA 取矩形：`导出选中表 (1458,727)-(1543,752)`、`全选 (1500,607)` |
| 勾选变反选 | 网格复选框是**切换**语义 | 先点「全选」（幂等），不要盲点行 |
| 选目录对话框不确认 | SHBrowseForFolder 只认**已存在目录** | 先 `os.makedirs`，设路径后发 `WM_COMMAND IDOK` |
| 产物找不到 | GBQ 有时忽略设定目录，写回 `Documents\<工程名>` | 用"最近 5 分钟 xls"回收 |
| 单本失败 | 启动延迟/弹窗未处理 | 重试时把等待加到 15 秒、行位改 5,6,7 |

## 三、验收判据

1. 导出件 sheet 名含「表-09 综合单价分析表」才算成功；
2. `ingest_table09_dir.py` 输出「新增 N 对」；
3. `measure_coverage.py` 输出配对/清单/多套法/房建抽样覆盖。

## 四、当前基线（2026-11-21）

```
工程 80 本 → 导出 80 本 → 含表-09 77 本
bill_quota_ref_all：1,263 对 / 616 清单 / 235 多套法
专业分布：01 房建 1097｜02 装饰 106｜04 市政 56｜03 安装 1
折算含量异常 262 条（20.7%，不进历史套法，只作线索）
房建抽样覆盖 42/150 = 28.0%
```

## 五、已知限制

- 市政/安装书库缺失，04/03 专业套法极少，做这两专业方案会大量落空；
- 含量异常（>10 或 ≤0）多为定额单位换算所致，系统已按口径过滤，不做二次推断；
- 2024 定额一律「待核实」，不出审定件。
