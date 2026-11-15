# -*- coding: utf-8 -*-
"""给 13 本表-05 产物做一次带 sha256 + mtime 的快照。

为什么要有这个文件（2026-11-13 实测教训）：
  13 本在 09:03:02–09:03:23 被整批重写。09:02 之前读到的「12 本无 source_id」
  与 09:03:30 之后读到的「13 本 100% 有 source_id」都是真读数，结论却相反。
  所以任何引用表-05 数字的结论，必须同时给 sha256 前 8 位与生成时间；
  两次读到的 sha 不同 = 读到中间态，该数作废重取。
"""
import glob
import hashlib
import json
import os
import sys
import time

sys.stdout.reconfigure(encoding="utf-8")
WS = r"D:\dsh\计价软件"
OUT = os.path.join(WS, "out", "real", "表05_产物快照.json")
BATCH_WINDOW = 300      # 13 本同一次重出的 mtime 跨度上限（秒）


def main():
    items = []
    for fp in sorted(glob.glob(os.path.join(WS, "out", "projects", "real", "*", "out",
                                           "表-05_主要材料及价差_*.json"))):
        if "验证" in fp or "LIMITED" in fp:
            continue
        with open(fp, "rb") as fh:
            data = fh.read()
        d = json.loads(data.decode("utf-8"))
        rows = d.get("行", []) or []
        ok = [r for r in rows if r.get("status") in ("可算", "可算（换算）")]
        l0 = [r for r in ok if r.get("source_id") or r.get("source_line")]
        items.append({
            "工程": d.get("工程"),
            "文件": os.path.relpath(fp, WS).replace("\\", "/"),
            "sha256_8": hashlib.sha256(data).hexdigest()[:8].upper(),
            "字节": len(data),
            "mtime": time.strftime("%Y-%m-%d %H:%M:%S",
                                   time.localtime(os.path.getmtime(fp))),
            "可算行": len(ok),
            "行级出处行": len(l0),
            "出处覆盖率": round(len(l0) / len(ok) * 100, 1) if ok else None,
            "价差合计": d.get("价差合计"),
        })

    summary = {
        "快照时间": time.strftime("%Y-%m-%d %H:%M:%S"),
        "说明": "引用表-05 任一数字时必须同时报 sha256_8 与 mtime；"
                "两次读到不同 sha 即为中间态，该数作废。",
        "本数": len(items),
        "可算行合计": sum(i["可算行"] for i in items),
        "行级出处合计": sum(i["行级出处行"] for i in items),
        "明细": items,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, OUT)                     # 原子落盘：读者永不见半份
    sha = hashlib.sha256(open(OUT, "rb").read()).hexdigest()[:8].upper()

    # 混批检测：13 本必须同一次重出。mtime 跨度超过 BATCH_WINDOW 秒即判混批、exit 2。
    # 2026-11-13 实测：09:18 那次重出跑到一半时，8 本已是 09:18、5 本还是 09:16，
    # 此时任何汇总数（可算 115 等）都是拼起来的，看着正常、其实跨两批。
    ts = sorted(time.mktime(time.strptime(i["mtime"], "%Y-%m-%d %H:%M:%S")) for i in items)
    spread = ts[-1] - ts[0] if ts else 0
    mixed = spread > BATCH_WINDOW
    summary["mtime跨度秒"] = round(spread, 1)
    summary["批次状态"] = "MIXED" if mixed else "SINGLE"

    print("SNAPSHOT=%s sha256_8=%s" % (os.path.basename(OUT), sha))
    print("  %d 本｜可算行 %d｜行级出处 %d（%.1f%%）｜mtime 跨度 %.1fs｜%s"
          % (summary["本数"], summary["可算行合计"], summary["行级出处合计"],
             summary["行级出处合计"] / summary["可算行合计"] * 100,
             spread, summary["批次状态"]))
    for i in items:
        print("  %-12s %s %s 可算=%2d 出处=%2d"
              % (i["工程"][-10:], i["sha256_8"], i["mtime"][11:], i["可算行"], i["行级出处行"]))
    return 2 if mixed else 0


if __name__ == "__main__":
    raise SystemExit(main())
