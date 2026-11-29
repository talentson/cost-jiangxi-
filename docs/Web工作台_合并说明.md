# 界面合并说明（2026-11-29 定案）

## 决策
采用**方案 1**：以「编制台」（`tools/web/app.py` + `tools/web/static/index.html`）为唯一外壳，
把 DSH 侧的功能模块以页面 + `/mod` 路由方式接入。

## 入口
| 入口 | 地址 | 说明 |
|---|---|---|
| **编制台（主）** | `tools/web/app.py` 的 `/` | 导入表-08/09、三栏编制、组价导出 |
| 模块页（并入） | 同一外壳的导航按钮 | 定额库推荐 / 人材机汇总 / 造价指标 / 数据质量 |
| 旧工作台（只读参考） | `app/main.py` 的 `/` 与 `/classic` | 保留对照，不再作为主路径 |

## 接入方式
1. `app/modules_api.py` 提供 `APIRouter(prefix="/mod")`：projects/health/quota-quality/
   {pid}/tree|coverage|indicators|resources|measure|other|suggest；
2. `tools/web/app.py` 在挂载 v1 路由后 `include_router(mod_router)`（失败不影响编制台）；
3. `tools/web/static/index.html` 新增 4 个导航按钮 + 4 个 pane + 加载函数。

## 两套工程库
- 编制台：`out/projects/v1`（导入件派生）
- 模块页：`out/<pid>/project.db`（service 工程库）
模块页带独立工程下拉（`/mod/projects`），暂不强行统一存储；统一台账见 `docs/reference/工程组价覆盖.md`。

## 验证
- `tests/test_web_v1_modules.py` 4 例：外壳导航/面板存在、`/mod` 各接口 200；
- `tests -k web_v1` 66 例保持通过。
