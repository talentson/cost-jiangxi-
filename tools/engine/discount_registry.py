# -*- coding: utf-8 -*-
"""下浮/让利系数登记（唯一事实源 out\\real\\下浮率登记.json）。

口径（2026-11-15 用户确认）：下浮系数是**单项合同约定**，不是通用/模板级约定；
一条登记只服务其合同内的工程，loader 不提供任何全局默认（R-D6）。

2026-11-10 更正：表-04 `总造价/税基 = 1.03005` 不是混口径，而是 1.09（税金）× 0.945
（下浮 5.5%）的合成系数。判据规则见登记文件 rules.R-D1~R-D4：
  - 有登记 → 按下浮后口径判正常（依据未取得则仍标待核实）；
  - 无登记但比值异常 → DISCOUNT_UNEXPLAINED（不得定性为计算错误）；
  - 输出总造价必须同时给「下浮前」「下浮后」两个数。
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(os.path.dirname(HERE))
DEFAULT_PATH = os.path.join(WS, "out", "real", "下浮率登记.json")

_cache = {"path": None, "mtime": None, "data": None}


def load(path=None):
    """读登记文件（带 mtime 缓存）。文件不存在/损坏 → 返回空登记（判据按无登记处理）。"""
    p = path or os.environ.get("JX_DISCOUNT_REGISTRY") or DEFAULT_PATH
    try:
        mtime = os.path.getmtime(p)
    except OSError:
        return {"entries": [], "rules": {}, "_path": p, "_exists": False}
    if _cache["path"] != p or _cache["mtime"] != mtime:
        try:
            with open(p, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            data = {"entries": []}
        data["_path"] = p
        data["_exists"] = True
        _cache.update({"path": p, "mtime": mtime, "data": data})
    return _cache["data"]


def lookup(road=None, name=None, dir_name=None, path=None):
    """按 工程名/道路/目录名 找登记条目；找不到返回 None（→ DISCOUNT_UNEXPLAINED）。"""
    data = load(path)
    cands = [x for x in (name, road, dir_name) if x]
    if not cands:
        return None
    for e in data.get("entries") or []:
        # R-D6：下浮按单项合同登记，is_general=true 的条目一律不参与匹配
        # （用户 2026-11-15 确认：0.945 是单项合同约定，不是通用约定）
        if e.get("is_general"):
            continue
        for proj in e.get("applies_to_projects") or []:
            for c in cands:
                if proj == c or proj.endswith(c) or c.endswith(proj):
                    return e
        if e.get("applies_to_dir") and any(c.endswith(e["applies_to_dir"]) for c in cands):
            return e
    return None


def factor_of(entry, D):
    """取系数 Decimal；无系数返回 None。"""
    if not entry or not entry.get("factor"):
        return None
    try:
        return D(str(entry["factor"]))
    except Exception:
        return None
