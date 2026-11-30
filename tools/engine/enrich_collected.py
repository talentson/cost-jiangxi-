# -*- coding: utf-8 -*-
"""对已采链接抓正文，补「招标控制价/中标价/建设单位」，并与台账对照。"""
from __future__ import annotations

import json
import os
import re
import ssl
import sys
import urllib.request

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out"))
BASE = os.path.join(ROOT, "造价资料采集-江西")
DATA = os.path.join(BASE, "data.jsonl")
OUT = os.path.join(BASE, "02_官方抓取", "enriched.jsonl")
NUM = r"([0-9][0-9,]*\.?\d*)"


def _ctx():
    ctx = ssl.create_default_context()
    ctx.options |= getattr(ssl, "OP_LEGACY_SERVER_CONNECT", 0x4)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


def fetch(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    html = urllib.request.urlopen(req, timeout=25, context=_ctx()).read().decode("utf-8", "replace")
    text = re.sub(r"<script.*?</script>", " ", html, flags=re.S)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text)


def parse(text: str) -> dict:
    out = {}
    for key, pat in (("招标控制价", r"招标控制价[^\d]{0,24}" + NUM),
                     ("中标价", r"中标价[^\d]{0,24}" + NUM),
                     ("投标报价", r"投标报价[^\d]{0,24}" + NUM),
                     ("合同金额", r"合同金额[^\d]{0,24}" + NUM),
                     ("最高投标限价", r"最高投标限价[^\d]{0,24}" + NUM),
                     ("预算金额", r"(?:预算金额|采购预算|采购金额)[^\d]{0,24}" + NUM),
                     ("成交金额", r"(?:成交金额|中标（成交）金额|中标\(成交\)金额)[^\d]{0,24}" + NUM)):
        for m in re.finditer(pat, text):
            seg = text[m.start():m.end() + 8]
            if "年" in seg or "月" in seg or "日" in seg:
                continue                              # 「控制价…2022年」这类误命中
            if key == "招标控制价" and ("投标报价" in seg or "中标价" in seg):
                continue                              # 控制价栏为空时别把报价当控制价
            try:
                v = float(m.group(1).replace(",", ""))
            except ValueError:
                continue
            if v < 1000:
                continue
            tail = text[m.end():m.end() + 2]
            if tail.startswith("万"):
                v *= 10000
            out[key] = round(v, 2)
            break
    m = re.search(r"招标人\s*[|｜]?\s*([^\s|｜]{4,30})", text)
    if m:
        out["招标人"] = m.group(1)
    m = re.search(r"工程地址\s*[|｜]?\s*([^\s|｜]{2,40})", text)
    if m:
        out["工程地址"] = m.group(1)
    m = re.search(r"建筑面积\s*[|｜]?\s*([\d,\.]+)\s*(?:㎡|m2|平方米)", text)
    if m:
        try:
            out["建筑面积"] = round(float(m.group(1).replace(",", "")), 2)
        except ValueError:
            pass
    m = re.search(r"(?:全长|路线长|道路全长|长度)\s*[|｜]?\s*约?\s*([\d,\.]+)\s*(km|公里|米|m)", text)
    if m:
        try:
            v = float(m.group(1).replace(",", ""))
            out["长度米"] = round(v * 1000 if m.group(2) in ("km", "公里") else v, 1)
        except ValueError:
            pass
    return out


def _one(r: dict) -> dict:
    try:
        text = fetch(r["链接"])
    except Exception as exc:
        return {**r, "抓取": "失败:%s" % type(exc).__name__}
    info = parse(text)
    return {**r, **info, "抓取": "OK", "正文字数": len(text)}


def main(limit: int = 80) -> int:
    rows = [json.loads(l) for l in open(DATA, encoding="utf-8") if l.strip()]
    force = "--force" in sys.argv
    done = set()
    if os.path.isfile(OUT) and not force:
        for line in open(OUT, encoding="utf-8"):
            try:
                done.add(json.loads(line).get("链接"))
            except json.JSONDecodeError:
                continue
    out_rows = []
    got = 0
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    fh = open(OUT, "a", encoding="utf-8")
    from concurrent.futures import ThreadPoolExecutor, as_completed
    pending = [r for r in rows if r.get("链接") not in done][:limit]
    with ThreadPoolExecutor(max_workers=6) as ex:
        futs = {ex.submit(_one, r): r for r in pending}
        for fut in as_completed(futs):
            rec = fut.result()
            got += 1
            out_rows.append(rec)
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            fh.flush()
            print("  %d %s | 控制价 %s | 中标价 %s" % (got, rec.get("项目名称", "")[:16],
                  rec.get("招标控制价", "-"), rec.get("中标价", "-")), flush=True)
    for r in []:
        if r.get("链接") in done:
            continue
        if got >= limit:
            break
        try:
            text = fetch(r["链接"])
        except Exception as exc:
            rec = {**r, "抓取": "失败:%s" % type(exc).__name__}
            out_rows.append(rec)
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n"); fh.flush()
            continue
        info = parse(text)
        got += 1
        rec = {**r, **info, "抓取": "OK", "正文字数": len(text)}
        out_rows.append(rec)
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n"); fh.flush()
        print("  %d %s | 控制价 %s | 中标价 %s" % (got, r.get("项目名称","")[:16],
              info.get("招标控制价","-"), info.get("中标价","-")), flush=True)
    fh.close()
    ok = sum(1 for r in out_rows if r.get("抓取") == "OK")
    ctrl = sum(1 for r in out_rows if r.get("招标控制价"))
    win = sum(1 for r in out_rows if r.get("中标价"))
    print("抓取 %d 条（成功 %d），补到控制价 %d 条、中标价 %d 条" % (len(out_rows), ok, ctrl, win))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(int(sys.argv[1]) if len(sys.argv) > 1 else 80))
