# -*- coding: utf-8 -*-
"""对官方池（pool.jsonl）抓详情，解析控制价/中标价，输出 pool_enriched.jsonl。"""
from __future__ import annotations

import importlib.util
import json
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("en", os.path.join(HERE, "enrich_collected.py"))
en = importlib.util.module_from_spec(spec)
spec.loader.exec_module(en)

ROOT = en.ROOT
POOL = os.path.join(ROOT, "造价资料采集-江西", "02_官方抓取", "pool.jsonl")
OUT = os.path.join(ROOT, "造价资料采集-江西", "02_官方抓取", "pool_enriched.jsonl")


def main(limit: int = 300) -> int:
    rows = [json.loads(l) for l in open(POOL, encoding="utf-8") if l.strip()]
    done = set()
    if os.path.isfile(OUT):
        for line in open(OUT, encoding="utf-8"):
            try:
                done.add(json.loads(line).get("infoid"))
            except json.JSONDecodeError:
                continue
    pending = [r for r in rows if r.get("infoid") not in done][:limit]
    from concurrent.futures import ThreadPoolExecutor, as_completed
    ok = ctrl = win = 0
    fh = open(OUT, "a", encoding="utf-8")
    with ThreadPoolExecutor(max_workers=6) as ex:
        futs = {ex.submit(en._one, r): r for r in pending}
        for fut in as_completed(futs):
            rec = fut.result()
            ok += rec.get("抓取") == "OK"
            ctrl += 1 if rec.get("招标控制价") else 0
            win += 1 if rec.get("中标价") else 0
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            fh.flush()
    fh.close()
    print("池抓取 %d 条（成功 %d），控制价 %d、中标价 %d" % (len(pending), ok, ctrl, win))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(int(sys.argv[1]) if len(sys.argv) > 1 else 300))
