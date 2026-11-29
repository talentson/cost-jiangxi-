# -*- coding: utf-8 -*-
"""T-20261123-006：组价结果卡是否按 `/price` 原文列出对照口径（只取证，不改页面/接口）。

复用 `drive_web_visual.py` 的最小 CDP 客户端，真浏览器、真点击：
  导入 19# 楼样本 → 点「组价出数」→ 抓 `/price` 原始响应（Network.getResponseBody）
  → 读结果卡 `#v1-alt-calibers` / `#v1-quantity` / `#v1-amount` 的可见文本
  → 逐条核对标签、A、人工、总价是否照抄，同一条内是否同一次复算。

用法：
    python tools/qa/verify_altcard_ui.py --url http://127.0.0.1:8931/ \
        --file "samples/导出/gbq_all/19#楼室外钢梯/19#楼室外钢梯.xls" \
        --outdir "out/qa/T-20261123-006_ui_evidence"

产物：<outdir>/log_altcard.json、01_组价结果卡_对照口径.png、02_结果卡_全卡.png
退出码 0=取证完成（不代表页面满足全部验收）；2=取证未完成。
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import drive_web_visual as D  # noqa: E402


def _money_in(text: str, value) -> bool:
    return value is not None and str(value) in text


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True)
    ap.add_argument("--file", required=True)
    ap.add_argument("--system", default="jx-2013-2004")
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--chrome", default=D.CHROME)
    ap.add_argument("--debug-port", type=int, default=9341)
    args = ap.parse_args(argv)
    args.debug_port = args.debug_port
    outdir = Path(args.outdir); outdir.mkdir(parents=True, exist_ok=True)

    chrome, profile = D._launch(args)
    log = {"task": "T-20261123-006", "url": args.url, "file": args.file,
           "outdir": str(outdir), "checks": {}}
    cdp = None
    try:
        cdp = D.CDP(D.chrome_ws(args.debug_port))
        D._open_page(cdp, args)
        # 首屏引导会盖住结果区；只关闭引导，不改页面行为
        if cdp.ev("!!(document.querySelector('#welcome')||{}).classList&&"
                  "document.querySelector('#welcome').classList.contains('on')"):
            cdp.ev("(document.querySelector('#w-close').click(), 1)")
            time.sleep(0.3)
        D._do_import(cdp, args, settle=True)
        cdp.wait_for("document.querySelectorAll('#imp-result tbody tr').length>0",
                     "导入出清单", timeout=180)
        log["import"] = {
            "rows": cdp.ev("document.querySelectorAll('#imp-result tbody tr').length"),
            "state": cdp.ev("document.querySelector('#imp-state').textContent"),
            "project_id": cdp.ev("(typeof v1Pid==='string')?v1Pid:null"),
            "system_id": cdp.ev("(v1Meta||{}).system_id||null"),
        }
        pid = log["import"]["project_id"]
        assert pid, "导入后没有 v1Pid"

        # 抓本次点击真正发出的 /price 请求与响应，而不是事后重放
        cdp.call("Network.enable")
        cdp.events.clear()
        cdp.ev("(document.querySelector('.v1-price').click(), 1)")
        cdp.wait_for("!!document.querySelector('#v1-price-out .card')",
                     "组价结果卡", timeout=300)
        cdp.wait_for("!!document.querySelector('#v1-alt-calibers')", "对照口径区域", timeout=60)
        time.sleep(1.0)

        price_resp, price_body = None, None
        for e in reversed(cdp.events):
            if e.get("method") == "Network.responseReceived":
                url = str((e.get("params", {}).get("response") or {}).get("url") or "")
                if url.endswith("/price"):
                    rid = e["params"]["requestId"]
                    try:
                        rb = cdp.call("Network.getResponseBody", {"requestId": rid})
                        raw = rb.get("body") or ""
                        price_body = (raw.decode("utf-8", "replace")
                                      if rb.get("base64Encoded") else raw)
                    except Exception as exc:       # 体被回收就退回页面里的对象，并留痕
                        log["network_body_error"] = str(exc)
                    price_resp = e
                    break
        if price_body:
            try:
                price_json = json.loads(price_body)
            except Exception as exc:
                log["network_body_parse_error"] = str(exc)
                price_json = None
        else:
            price_json = None
        if price_json is None:
            price_json = json.loads(cdp.ev("JSON.stringify(v1LastPrice)") or "null")
            log["price_json_source"] = "page.v1LastPrice（未取到原始响应体）"
        else:
            log["price_json_source"] = "Network.getResponseBody（本次点击的原始响应）"
        log["price_request"] = {
            "url": (price_resp or {}).get("params", {}).get("response", {}).get("url"),
            "status": (price_resp or {}).get("params", {}).get("response", {}).get("status"),
        }
        log["price_response"] = {
            "system_id": price_json.get("system_id"),
            "qty_basis": price_json.get("qty_basis"),
            "alt_count": len(price_json.get("alt_calibers") or []),
            "alt_calibers": price_json.get("alt_calibers"),
            "total": price_json.get("total"),
            "total_status": price_json.get("total_status"),
        }

        # 结果卡可见文本（用户看到的原文）
        dom = cdp.ev("""(()=>{
          const card=document.querySelector('#v1-price-out .card');
          const q=document.querySelector('#v1-quantity');
          const a=document.querySelector('#v1-alt-calibers');
          const amt=document.querySelector('#v1-amount');
          return {
            card: !!card,
            quantity: q?q.innerText:null,
            alt: a?a.innerText:null,
            alt_html: a?a.innerHTML:null,
            amount: amt?amt.innerText:null,
            card_text: card?card.innerText:null
          };})()""")
        log["dom"] = dom
        alt_text = dom.get("alt") or ""
        prefix = "对照口径（接口原文，不相加）："
        item_text = alt_text[len(prefix):] if alt_text.startswith(prefix) else alt_text
        lines = [s.strip() for s in item_text.split("；") if s.strip()]

        alts = price_json.get("alt_calibers") or []
        rows = []
        for i, alt in enumerate(alts):
            label = str(alt.get("label") or "")
            line = next((ln for ln in lines if ln.startswith(label)), None)
            row = {
                "i": i + 1,
                "label": label,
                "A": alt.get("A"),
                "labor": alt.get("labor"),
                "total": alt.get("total"),
                "line": line,
                "label_in_dom": label in alt_text,
                "A_in_line": _money_in(line or "", alt.get("A")),
                "labor_in_line": _money_in(line or "", alt.get("labor")),
                "total_in_line": _money_in(line or "", alt.get("total")),
            }
            row["triple_same_line"] = (row["A_in_line"] and row["labor_in_line"]
                                      and row["total_in_line"])
            rows.append(row)
        log["rows"] = rows

        # 已公布锚：A6-29 两行各自闭合，且 5,246.48 与 8,634.87 不同行
        def by_label(fragment):
            return next((r for r in rows if fragment in r["label"]), None)

        a629_base = by_label("A6-29·库内基价")
        a629_labor = by_label("A6-29·接人工")
        log["anchors"] = {
            "a629_base": a629_base,
            "a629_labor": a629_labor,
            "no_cross_pair_5246_8634": all(
                not (("5,246.48" in (r["line"] or "")) and ("8,634.87" in (r["line"] or "")))
                for r in rows),
            "a629_base_expected": {"A": "5,246.48", "labor": "744.48", "total": "6,938.11"},
            "a629_labor_expected": {"A": "6,529.52", "labor": "2,027.52", "total": "8,634.87"},
        }
        checks = {
            "card_present": bool(dom.get("card")),
            "alt_block_present": bool(dom.get("alt")),
            "qty_basis_is_list_caliber": price_json.get("qty_basis") == "按清单量折算口径",
            "dom_quantity_matches_interface": bool(dom.get("quantity")) and
                ("按清单量折算口径" in (dom.get("quantity") or "")),
            "alt_line_count_equals_response_count": len(lines) == len(alts),
            "labels_all_present": all(r["label_in_dom"] for r in rows) and bool(rows),
            "totals_all_present": all(r["total_in_line"] for r in rows) and bool(rows),
            "A_all_present_in_card": all(r["A_in_line"] for r in rows) and bool(rows),
            "labor_all_present_in_card": all(r["labor_in_line"] for r in rows) and bool(rows),
            "triple_same_line_all_rows": all(r["triple_same_line"] for r in rows) and bool(rows),
            "triple_same_line_rows": sum(1 for r in rows if r["triple_same_line"]),
            "a629_base_total_visible": bool(a629_base and a629_base.get("total_in_line")),
            "a629_labor_total_visible": bool(a629_labor and a629_labor.get("total_in_line")),
            "no_cross_pair_5246_8634": log["anchors"]["no_cross_pair_5246_8634"],
            "extra_lines_not_in_response": len(lines) - len(alts),
        }
        log["checks"] = checks
        log["verdict"] = {
            "labels_and_total": ("PASS" if checks["labels_all_present"]
                                 and checks["totals_all_present"]
                                 and checks["alt_line_count_equals_response_count"] else "FAIL"),
            "A_labor_triple_on_card": ("PASS" if checks["triple_same_line_all_rows"] else "FAIL"),
            "note": ("结果卡逐条照抄标签与总价；A/人工若未出现在同一行，"
                     "则四列同次复算无法在卡内核对。"),
        }

        # 截图：对照口径块 + 全卡（先滚到可见区，再按元素裁剪）
        if cdp.ev("!!document.querySelector('#v1-alt-calibers')"):
            cdp.ev("document.querySelector('#v1-alt-calibers').scrollIntoView({block:'center'});1")
            time.sleep(0.4)
            box = cdp.ev("""(()=>{const r=document.querySelector('#v1-alt-calibers')
              .getBoundingClientRect();return {x:r.x,y:r.y,width:r.width,height:r.height};})()""")
            if box and box["width"] > 0:
                pad = 12
                D.shot(cdp, outdir / "01_组价结果卡_对照口径.png", clip={
                    "x": max(0, box["x"] - pad), "y": max(0, box["y"] - pad),
                    "width": min(1600, box["width"] + 2 * pad),
                    "height": box["height"] + 2 * pad, "scale": 2,
                })
        cdp.ev("document.querySelector('#v1-price-out .card').scrollIntoView({block:'start'});1")
        time.sleep(0.4)
        box = cdp.ev("""(()=>{const r=document.querySelector('#v1-price-out .card')
          .getBoundingClientRect();return {x:r.x,y:r.y,width:r.width,height:Math.min(r.height,1400)};})()""")
        if box and box["width"] > 0:
            D.shot(cdp, outdir / "02_结果卡_全卡.png", clip={
                "x": max(0, box["x"]), "y": max(0, box["y"]),
                "width": min(1600, box["width"]), "height": box["height"], "scale": 1,
            })
        (outdir / "log_altcard.json").write_text(
            json.dumps(log, ensure_ascii=False, indent=2), encoding="utf-8")
        print("ALTCARD=%s labels=%s totals=%s triple_rows=%d/%d qty=%s" % (
            "EVIDENCE_OK" if checks["card_present"] and checks["alt_block_present"] else "NO_CARD",
            checks["labels_all_present"], checks["totals_all_present"],
            checks["triple_same_line_rows"], len(rows), price_json.get("qty_basis")))
        return 0
    finally:
        if cdp:
            cdp.ws.close()
        D._kill(chrome, profile)


if __name__ == "__main__":
    sys.exit(main())
