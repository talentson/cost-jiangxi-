# -*- coding: utf-8 -*-
"""Phase 0 基线报告：把真实流水线产物渲染成 Markdown（只读，不写库、不装依赖）。

消费：
  · metrics.json —— `{"env": {...}, "m1": {...}, "m2": {...}, "m3": {...}}`
  · corpus.tsv   —— Task 5 `write_manifest.read_tsv` 读回的书单

产出六节：`## 环境` / `## 语料` / `## M1 定额覆盖` / `## M2 2017 覆盖` /
`## M3 L1 基线` / `## 缺口与下一步`。

口径红线：
  · 缺失 / None / 空串的数字一律写「未取到」，**绝不补 0**；真实的 0 才写 0。
  · M3 同时给 comparable 计数与它占 total 的份额，不只报 ±0.01 命中率。
  · 没有带价 2017 书时显式写「2017 金额精度未开工（缺带价书）」，不伪造覆盖。
  · 缺口每条必须带责任方（数据侧 / 引擎 / 界面 / 用户）和下一步动作。
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from decimal import Decimal, InvalidOperation

# 仓库根（tools/qa/recon 的上三级）；CLI 直接跑时 sys.path[0] 是脚本目录，需补仓库根。
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
if __package__ in (None, ""):  # pragma: no cover - CLI bootstrap
    if _REPO_ROOT not in sys.path:
        sys.path.insert(0, _REPO_ROOT)

from tools.qa.recon.write_manifest import read_tsv  # noqa: E402

__all__ = ["read_excluded_stats", "render", "main"]

_MISSING = "未取到"
_NONE_TEXT = "无"
_TRUE_WORDS = ("true", "yes", "1", "是")
_FALSE_WORDS = ("false", "no", "0", "否")


# --------------------------------------------------------------------------- 取值助手


def _num(value) -> str:
    """数字/文本单元格 → 字符串；缺失（None/空串）→「未取到」。真实 0 照写 0。"""
    if value is None:
        return _MISSING
    if isinstance(value, bool):
        return "是" if value else "否"
    if isinstance(value, (int, float, Decimal)):
        return str(value)
    text = str(value).strip()
    return text if text else _MISSING


def _flag(value) -> str:
    """布尔字段 → 是/否；缺失 → 未取到；无法识别的原样返回。"""
    if value is None:
        return _MISSING
    if isinstance(value, bool):
        return "是" if value else "否"
    text = str(value).strip()
    if not text:
        return _MISSING
    low = text.lower()
    if low in _TRUE_WORDS:
        return "是"
    if low in _FALSE_WORDS:
        return "否"
    return text


def _list_text(value) -> str:
    """列表字段 → 分号拼接；空列表 →「无」；缺失 →「未取到」。"""
    if value is None:
        return _MISSING
    if isinstance(value, (list, tuple)):
        if not value:
            return _NONE_TEXT
        return "；".join(str(x) for x in value)
    text = str(value).strip()
    return text if text else _MISSING


def _buckets(value) -> str:
    """dict 分桶 → `k=v；k=v`；空/缺失 →「未取到」。"""
    if not isinstance(value, dict) or not value:
        return _MISSING
    return "；".join("%s=%s" % (k, _num(v)) for k, v in sorted(value.items()))


def _pct(part, whole) -> str:
    """part/whole → 一位小数百分比；任一侧缺失或 whole<=0 →「未取到」。全程 Decimal。"""
    if part is None or whole is None:
        return _MISSING
    try:
        a = Decimal(str(part).strip())
        b = Decimal(str(whole).strip())
    except (InvalidOperation, ValueError, AttributeError):
        return _MISSING
    if not a.is_finite() or not b.is_finite() or b <= 0:
        return _MISSING
    return "%s%%" % (a * 100 / b).quantize(Decimal("0.1"))


def _as_int(value) -> int:
    """数值字段 → int（用于「是否要生成缺口行」的判定）；不可解析当 0。"""
    try:
        return int(str(value).strip())
    except (TypeError, ValueError, AttributeError):
        return 0


def _section(metrics: dict, key: str) -> dict:
    value = metrics.get(key)
    return value if isinstance(value, dict) else {}


def _has_priced_2017(m2: dict) -> bool:
    """是否显式声明了带价 2017 书。默认 False（没声明就按没有处理，不伪造覆盖）。"""
    for key in ("has_2017_priced_book", "priced_book", "priced_2017"):
        value = m2.get(key)
        if value is True:
            return True
        if isinstance(value, str) and value.strip().lower() in _TRUE_WORDS:
            return True
    return False


def _cell(value, missing: str = _MISSING) -> str:
    """语料表单个单元格：空串按 missing 处理（exclude_reason 用「无」）。"""
    if value is None or (isinstance(value, str) and not value.strip()):
        return missing
    return _num(value)


def read_excluded_stats(path) -> dict:
    """读 `excluded.tsv` → 由文件**实测**得出的排除计数，不硬编码任何数字。

    列格式：`book_id / path / exclude_reason / superseded_by`（首行表头跳过）；
    物理空行与全空行跳过。返回 `total`（数据行数）、`superseded`（exclude_reason
    恰为 `superseded` 的行数）、`by_reason`（各原因计数）、`path`。
    """
    raw_rows: list[list[str]] = []
    with open(os.fspath(path), "r", encoding="utf-8-sig", newline="") as fh:
        for raw in csv.reader(fh, delimiter="\t"):
            if not raw or all(not cell.strip() for cell in raw):
                continue
            raw_rows.append(raw)
    if raw_rows and "exclude_reason" in raw_rows[0]:
        raw_rows = raw_rows[1:]

    by_reason: dict[str, int] = {}
    for row in raw_rows:
        reason = row[2].strip() if len(row) > 2 else ""
        if not reason:
            reason = "未标注"
        by_reason[reason] = by_reason.get(reason, 0) + 1
    return {
        "path": os.fspath(path),
        "total": len(raw_rows),
        "superseded": by_reason.get("superseded", 0),
        "by_reason": by_reason,
    }


# --------------------------------------------------------------------------- 各节渲染


def _render_env(env: dict) -> list[str]:
    bt = env.get("basetemp")
    bt_text = (_num(bt.get("path")) + "（可写：" + _flag(bt.get("writable")) + "）") \
        if isinstance(bt, dict) else _MISSING
    return [
        "- Python：`%s`" % _num(env.get("python")),
        "- PYTHONIOENCODING=utf-8：`%s`" % _flag(env.get("utf8")),
        "- 系统临时目录（不是 pytest --basetemp；本次 basetemp 见命令）：`%s`" % bt_text,
        "- blocking（硬阻塞）：%s" % _list_text(env.get("blocking")),
        "- warnings（非阻塞缺口）：%s" % _list_text(env.get("warnings")),
    ]


def _render_corpus(manifest, excluded=None) -> list[str]:
    rows = list(manifest) if isinstance(manifest, (list, tuple)) else []
    count = _MISSING if manifest is None else str(len(rows))
    lines = ["- 选中书数：%s（产物 `out/qa/recon/corpus.tsv`）" % count, ""]
    lines.append("| book_id | family | profession_block | system_id | priced | exclude_reason |")
    lines.append("| --- | --- | --- | --- | --- | --- |")
    excluded_count = 0
    for book in rows:
        b = book if isinstance(book, dict) else {}
        reason = _cell(b.get("exclude_reason"), _NONE_TEXT)
        if reason not in (_NONE_TEXT, _MISSING):
            excluded_count += 1
        cells = (
            _cell(b.get("book_id")),
            _cell(b.get("family")),
            _cell(b.get("profession_block")),
            _cell(b.get("system_id")),
            _cell(b.get("priced")),
            reason,
        )
        lines.append("| " + " | ".join(cells) + " |")
    lines.append("")
    lines.append("- exclude_reason 汇总：%s 本有排除原因，其余 %s 本无（空值按无排除原因处理）。"
                 % (excluded_count, (len(rows) - excluded_count) if manifest is not None else _MISSING))
    # 缺的专业必须明写（spec §4 规则 2 / §13 裁决 2）：终审 Important 1 的披露口径，非解析器改动。
    lines.append("- 园林绿化工程：语料池 0 本（采集脚本 NAME_HINT 不含园林），本基线不覆盖；属数据侧缺口。")
    # 审计轨迹的数字全部由 read_excluded_stats 从 excluded.tsv 实测，不写死任何计数。
    if isinstance(excluded, dict):
        lines.append("- 审计轨迹：`excluded.tsv` %s 行（superseded %s；其余为 priced=0 / 无总价等排除）。"
                     % (_num(excluded.get("total")), _num(excluded.get("superseded"))))
    else:
        lines.append("- 审计轨迹：`excluded.tsv` %s（未提供或不可读，未取到行数）。" % _MISSING)
    return lines


def _render_m1(m1: dict) -> list[str]:
    err = m1.get("error")
    err_text = _NONE_TEXT if err is None or str(err).strip() == "" else str(err).strip()
    return [
        "- total（剥换后非空定额行，按行计含重复号）：%s" % _num(m1.get("total")),
        "- hit（库内命中行）：%s" % _num(m1.get("hit")),
        "- miss（库内未命中行）：%s" % _num(m1.get("miss")),
        "- 命中率 hit/total：%s" % _pct(m1.get("hit"), m1.get("total")),
        "- by_lib（各库命中的不同编号数）：%s" % _buckets(m1.get("by_lib")),
        "- error：%s" % err_text,
    ]


def _render_m2(m2: dict) -> list[str]:
    lines = [
        "- total（`official_quota_2017` 表行数）：%s" % _num(m2.get("total")),
        "- parse_ok（可解析行）：%s" % _num(m2.get("parse_ok")),
        "- verified（parse_ok 且名称+单位均非空）：%s" % _num(m2.get("verified")),
        "- 名称/单位校验通过率 verified/parse_ok：%s" % _pct(m2.get("verified"), m2.get("parse_ok")),
    ]
    if not _has_priced_2017(m2):
        lines.append(
            "- **2017 金额精度未开工（缺带价书）**：语料池内没有带价 2017 书；"
            "上述数字只是官方基价条目的解析/校验覆盖，不构成 2017 全书金额精度结论。"
        )
    else:
        lines.append("- 已声明带价 2017 书：金额精度仍须逐条 ±0.01 复算后方可声明。")
    return lines


# 已核实的 diff 抽样（来源：2026-11-23 用户提供的三条 spot-check；仅此三条，不外推）。
# 允许 metrics 的 m3.diff_notes 覆盖；没有该可选字段时用这三条已核实事实。
M3_DIFF_SPOT_CHECKS: tuple[str, ...] = (
    "A4-445：`37.7 × 3532.42 = 133,172.234` vs 源件 `133,171.48` → "
    "源件基价与库内基价不同，`DATA` 候选。",
    "A10-107：算得 `24,131.32` vs 源件 `28,874.81` → 疑似换算/不同子目，`CALIBER` 候选。",
    "A10-206：算得 `6,245.492` vs 源件 `6,245.51` → 分位四舍五入，非缺陷"
    " (兴丰丽园17# 表-01 行 A10-206)。",
)


def _render_m3(m3: dict) -> list[str]:
    nc = m3.get("not_comparable")
    lines = [
        "- total（参与基线行数）：%s" % _num(m3.get("total")),
        "- comparable（覆盖内可比行）：%s；占 total：%s"
        % (_num(m3.get("comparable")), _pct(m3.get("comparable"), m3.get("total"))),
        "- hit（|基价×数量 − 表内金额| ≤ 0.01）：%s" % _num(m3.get("hit")),
        "- diff（|差| > 0.01）：%s" % _num(m3.get("diff")),
        "- miss（库内查不到）：%s" % _num(m3.get("miss")),
        "- 可比行 ±0.01 命中率：%s" % _num(m3.get("rate")),
        "- not_comparable（覆盖外分桶，逐桶计数）：%s" % _buckets(nc),
    ]
    # 清单族样本极薄（终审 Important 2）：只披露，不改解析器、也不声明清单族精度。
    lines.append("- 清单族：2 本、M3 参与行约 11/1261；表-09 列位仅按锚书验证，"
                 "Phase 1 必须多书校验后再把清单族纳入精度结论。")
    if _as_int(m3.get("diff")):
        notes = m3.get("diff_notes")
        if not isinstance(notes, (list, tuple)) or not notes:
            notes = M3_DIFF_SPOT_CHECKS
        lines.append("- **差异不是同一类**（对 %s 行 diff 中的已核实抽样，不外推全量）："
                     % _num(m3.get("diff")))
        for note in notes:
            lines.append("  - %s" % note)
        lines.append("  - 结论：Phase 1 必须把差异分成 `DATA / CALIBER / BUG` 三类，"
                     "不能把 %s 行 diff 一律称为「引擎错误」。" % _num(m3.get("diff")))
    return lines


def _render_gaps(m1: dict, m2: dict, m3: dict, env: dict, manifest) -> list[str]:
    """缺口台账：每条 `[责任方] 下一步动作`，责任方限定数据侧/引擎/界面/用户。"""
    gaps: list[tuple[str, str]] = []

    # M1
    if _as_int(m1.get("miss")):
        gaps.append(("数据侧",
                     "M1 有 %s 行未命中：补录/修正定额编号映射（剥换后）到 sjms_quota.quota，"
                     "重跑 phase0_gate 复测命中率。" % _num(m1.get("miss"))))
    err = m1.get("error")
    if err is not None and str(err).strip():
        gaps.append(("数据侧",
                     "M1 定额库不可读（%s）：由数据侧修复库路径/只读权限，引擎不改库。"
                     % str(err).strip()))

    # M2
    if not _has_priced_2017(m2):
        gaps.append(("用户",
                     "提供一本带价 2017 书并登记来源，才能启动 2017 全书金额精度验证；"
                     "当前只报官方基价条目覆盖，不出精度结论。"))
    ok, verified = _as_int(m2.get("parse_ok")), _as_int(m2.get("verified"))
    if ok > verified:
        gaps.append(("数据侧",
                     "M2 有 %d 行 parse_ok=1 但名称/单位校验未过：回表补齐名称与单位，"
                     "重算 verified 后再引用。" % (ok - verified)))

    # M3
    if _as_int(m3.get("miss")):
        gaps.append(("数据侧",
                     "M3 miss %s 行（库内查不到）：补库或补编号映射后重跑 L1 基线。"
                     % _num(m3.get("miss"))))
    nc = m3.get("not_comparable")
    nc = nc if isinstance(nc, dict) else {}
    bucket_actions = (
        ("huan", "含「换」编号不参与金额比较", "引擎",
         "扩充换号换算规则并在 L1 明确标记，不走静默命中。"),
        ("unit_mismatch", "库内单位与行单位归一后不符", "引擎",
         "核对单位归一表与单位系数来源，给出可解释的换算后再纳入 comparable。"),
        ("no_qty", "数量缺失或非正", "数据侧",
         "回源补数量，不把缺数量行当 0 计算。"),
        ("no_amount", "金额缺失", "数据侧",
         "回源补表内金额，缺失行保留在覆盖外桶。"),
        ("ambiguous", "同号多候选价", "引擎",
         "按 (归一单位, 基价) 去歧义或显式报错，禁止静默取一条。"),
    )
    for key, label, party, action in bucket_actions:
        n = _as_int(nc.get(key))
        if n:
            gaps.append((party, "M3 not_comparable.%s（%s 行，%s）：%s" % (key, _num(n), label, action)))
    if _as_int(m3.get("diff")):
        gaps.append(("引擎",
                     "M3 diff %s 行：逐条核对库内基价×数量与表内金额，"
                     "区分库价陈旧与识别错误，形成差异清单。" % _num(m3.get("diff"))))

    # 环境
    warnings = env.get("warnings")
    if isinstance(warnings, (list, tuple)):
        for item in warnings:
            gaps.append(("用户", "环境缺口：%s；需先取得整备授权，本报告不擅自安装/升级。" % item))

    # 语料体系标注
    rows = list(manifest) if isinstance(manifest, (list, tuple)) else []
    undetermined = sum(
        1 for b in rows
        if isinstance(b, dict) and _cell(b.get("system_id")) in ("待核实", _MISSING)
    )
    if undetermined:
        gaps.append(("数据侧",
                     "语料中 %d 本 system_id 为「待核实/未取到」：补充注释来源或判定依据，"
                     "Phase 0 不默认任何体系。" % undetermined))

    # 界面落地（始终保留一条，确保缺口台账不空）
    gaps.append(("界面",
                 "把本报告 M1/M2/M3 与缺口台账接入对账界面，comparable 占比与「未取到」"
                 "必须显式展示，禁止把缺源显示为 0。"))

    return ["- [%s] %s" % (party, action) for party, action in gaps]


# --------------------------------------------------------------------------- 对外接口


def render(metrics, manifest, excluded=None) -> str:
    """渲染六节 Markdown。metrics 缺键 / None / 空串都安全降级为「未取到」。

    `excluded` 是可选的 `read_excluded_stats()` 结果；不给则审计行写「未取到」，
    原有 `render(metrics, manifest)` 两参调用保持不变。
    """
    metrics = metrics if isinstance(metrics, dict) else {}
    env = _section(metrics, "env")
    m1 = _section(metrics, "m1")
    m2 = _section(metrics, "m2")
    m3 = _section(metrics, "m3")

    lines = [
        "# Phase 0 基线报告（2026-11-23）",
        "",
        "> 口径：数字缺失/不可得写「未取到」，不以 0 冒充；2013/2024 待核实，2024 不出审定件。",
        "",
        "## 环境",
    ]
    lines += _render_env(env)
    lines += ["", "## 语料"]
    lines += _render_corpus(manifest, excluded)
    lines += ["", "## M1 定额覆盖"]
    lines += _render_m1(m1)
    lines += ["", "## M2 2017 覆盖"]
    lines += _render_m2(m2)
    lines += ["", "## M3 L1 基线"]
    lines += _render_m3(m3)
    lines += ["", "## 缺口与下一步"]
    lines += _render_gaps(m1, m2, m3, env, manifest)
    lines.append("")
    return "\n".join(lines)


def main(argv=None) -> int:
    """CLI：`--metrics PATH --manifest PATH --out PATH`。"""
    parser = argparse.ArgumentParser(description="渲染 Phase 0 基线报告（只读产物）")
    parser.add_argument("--metrics", required=True, metavar="PATH", help="metrics.json")
    parser.add_argument("--manifest", required=True, metavar="PATH", help="corpus.tsv")
    parser.add_argument("--out", required=True, metavar="PATH", help="输出 Markdown 路径")
    parser.add_argument("--env", metavar="PATH",
                        help="env_check.json（可选；默认取 metrics 同目录的同名文件）")
    parser.add_argument("--excluded", metavar="PATH",
                        help="excluded.tsv（可选；默认取 manifest 同目录的同名文件）")
    args = parser.parse_args(argv)

    try:
        with open(args.metrics, "r", encoding="utf-8-sig") as fh:
            metrics = json.load(fh)
        manifest = read_tsv(args.manifest, strict=True)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print("REPORT=FAIL 读取产物失败：%s: %s" % (type(exc).__name__, exc), file=sys.stderr)
        return 1
    if not isinstance(metrics, dict):
        metrics = {}

    # 环境节的可选输入：Task 1 的 env_check.json 与 metrics.json 同目录。
    # 读不到就保持缺源（渲染为「未取到」），不伪造、不影响主产物。
    env_path = args.env or os.path.join(
        os.path.dirname(os.path.abspath(args.metrics)), "env_check.json")
    if "env" not in metrics and os.path.exists(env_path):
        try:
            with open(env_path, "r", encoding="utf-8-sig") as fh:
                env_data = json.load(fh)
            if isinstance(env_data, dict):
                metrics["env"] = env_data
        except (OSError, ValueError, json.JSONDecodeError):
            pass

    # 排除计数从 excluded.tsv 实测，绝不写死；读不到就保持「未取到」，不影响主产物。
    excluded_path = args.excluded or os.path.join(
        os.path.dirname(os.path.abspath(args.manifest)), "excluded.tsv")
    excluded = None
    if os.path.exists(excluded_path):
        try:
            excluded = read_excluded_stats(excluded_path)
        except (OSError, ValueError, csv.Error):
            excluded = None

    text = render(metrics, manifest, excluded=excluded)
    path = os.path.abspath(args.out)
    parent = os.path.dirname(path)
    try:
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
    except OSError as exc:
        print("REPORT=FAIL 写报告失败：%s: %s" % (type(exc).__name__, exc), file=sys.stderr)
        return 1
    print("REPORT=OK %s" % path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
