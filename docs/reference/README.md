# 第三方参考（vendored）

## costing-master

- 上游：https://github.com/jayden-lg/costing-master
- 许可：MIT（见 `costing-master/LICENSE`）
- 用途：造价规则参考（清单体检、定额套用与换算、费用构成、结算审核等）
- 本地化：`tools/engine/boq_check.py` 把 `references/boq-check-rules.md` 的五要素与量价交叉规则实现为可机检代码；规则原文保持上游不变，便于对照升级
