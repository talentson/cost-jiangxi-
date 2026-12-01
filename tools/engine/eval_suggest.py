# -*- coding: utf-8 -*-
"""评估「清单→定额推荐」命中率：工程实际用的定额是否落在推荐 TopN 里。"""
from __future__ import annotations

import glob
import importlib.util
import json
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(HERE)), "out"))

spec = importlib.util.spec_from_file_location("sq", os.path.join(HERE, "suggest_quota.py"))
sq = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sq)
spec2 = importlib.util.spec_from_file_location("bcm", os.path.join(HERE, "bill_code_map.py"))
bcm = importlib.util.module_from_spec(spec2)
spec2.loader.exec_module(bcm)


def main(topk: int = 5) -> int:
    tot = hit = 0
    for path in sorted(glob.glob(os.path.join(ROOT, "projects", "v1", "*", "project.json"))):
        d = json.load(open(path, encoding="utf-8"))
        for u in d.get("project", {}).get("units", []):
            for sec in u.get("sections", []):
                for b in sec.get("bills", []):
                    actual = [str(q.get("no") or "") for q in (b.get("quotas") or [])]
                    actual = [a for a in actual if a]
                    if not actual:
                        continue
                    pre = bcm.recommend_prefix(b.get("code") or "")
                    pre = pre[:2] if pre else ""      # 专业缩写，覆盖所有年份
                    cands = []
                    for c in sq.suggest(b.get("name") or "", pre, topk):
                        cands.append(c["编号"].split("-", 1)[1] if "-" in c["编号"] else c["编号"])
                    tot += 1
                    got = any(a in cands for a in actual)
                    hit += 1 if got else 0
                    print("  %-14s %-12s 建议册 %-5s 实际 %-14s %s"
                          % (str(b.get("name"))[:12], str(b.get("code"))[:12], pre or "-",
                             ",".join(actual)[:14], "✓" if got else "✗"))
    print("Top%d 命中 %d / %d = %.0f%%" % (topk, hit, tot, 100.0 * hit / max(tot, 1)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
