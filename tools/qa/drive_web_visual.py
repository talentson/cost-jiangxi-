# -*- coding: utf-8 -*-
"""用 CDP 驱动本机 Chromium 走一遍「导入清单 → 挂不存在的定额 → 组价出数」，截图留证。

为什么手写 WebSocket：本机没有 playwright/selenium/websockets 任何一个可用的驱动或客户端，
只有 ms-playwright 下**已经解压**的 chromium 本体。CDP 是一条 HTTP 发现 + WS 命令的协议，
用标准库 socket 手搓一个最小客户端，就能驱动真浏览器（真 CSS、真 DOM、真点击），
比「把 HTML 片段塞进静态快照截图」更接近用户看到的东西。

用法（服务需先在跑；见 T-20261122-004 回执）：
    python tools/qa/drive_web_visual.py --url http://127.0.0.1:8899/ \
        --file "samples/导出/gbq_all/19#楼室外钢梯/19#楼室外钢梯.xls" \
        --system jx-2013-2004 --bill 010516001001 --quota-no ZZ-999 --quota-qty 1 \
        --outdir out/qa/T-20261122-004_目视证据

产物：<outdir>/log.json（每步读数）+ 若干 .png。退出码 0=全过程走通且看到标黄。
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import secrets
import socket
import struct
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

CHROME = (r"C:\Users\admin\AppData\Local\ms-playwright\chromium-1243"
          r"\chrome-win64\chrome.exe")


# --------------------------------------------------------------------- 最小 WS
class WS:
    """够用就好的 WebSocket 客户端：只做文本帧、只连本机 CDP。"""

    def __init__(self, url: str, timeout: float = 60.0):
        assert url.startswith("ws://"), url
        rest = url[len("ws://"):]
        hostport, _, path = rest.partition("/")
        host, _, port = hostport.partition(":")
        self.sock = socket.create_connection((host, int(port or 80)), timeout=timeout)
        self.sock.settimeout(timeout)
        key = base64.b64encode(secrets.token_bytes(16)).decode()
        req = ("GET /%s HTTP/1.1\r\nHost: %s\r\nUpgrade: websocket\r\n"
               "Connection: Upgrade\r\nSec-WebSocket-Key: %s\r\n"
               "Sec-WebSocket-Version: 13\r\n\r\n" % (path, hostport, key))
        self.sock.sendall(req.encode())
        head = b""
        while b"\r\n\r\n" not in head:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise RuntimeError("WS 握手被断开")
            head += chunk
        if b"101" not in head.split(b"\r\n", 1)[0]:
            raise RuntimeError("WS 握手失败：%r" % head[:200])
        self._buf = head.split(b"\r\n\r\n", 1)[1]

    # ---- 帧 ----
    def _read(self, n: int) -> bytes:
        out = self._buf
        while len(out) < n:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise RuntimeError("WS 连接被关闭")
            out += chunk
        self._buf = out[n:]
        return out[:n]

    def send_text(self, text: str) -> None:
        payload = text.encode()
        n = len(payload)
        header = bytearray([0x81])            # FIN + text
        if n < 126:
            header.append(0x80 | n)
        elif n < 65536:
            header.append(0x80 | 126)
            header += struct.pack(">H", n)
        else:
            header.append(0x80 | 127)
            header += struct.pack(">Q", n)
        mask = secrets.token_bytes(4)
        header += mask
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        self.sock.sendall(bytes(header) + masked)

    def recv_text(self) -> str:
        parts = []
        while True:
            b0, b1 = self._read(2)
            fin = b0 & 0x80
            opcode = b0 & 0x0F
            masked = b1 & 0x80
            n = b1 & 0x7F
            if n == 126:
                n = struct.unpack(">H", self._read(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._read(8))[0]
            mask = self._read(4) if masked else None
            data = self._read(n)
            if mask:
                data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
            if opcode == 0x8:
                raise RuntimeError("WS 收到关闭帧")
            if opcode in (0x9, 0xA):          # ping/pong 忽略
                continue
            parts.append(data)
            if fin:
                return b"".join(parts).decode("utf-8", "replace")

    def close(self) -> None:
        try:
            self.sock.close()
        except OSError:
            pass


class CDP:
    def __init__(self, ws_url: str):
        self.ws = WS(ws_url)
        self._id = 0
        self.events: list[dict] = []     # 非本请求的事件（异常/日志），排障时用

    def call(self, method: str, params: dict | None = None, timeout: float = 120.0):
        self._id += 1
        mid = self._id
        self.ws.send_text(json.dumps({"id": mid, "method": method, "params": params or {}}))
        deadline = time.time() + timeout
        while time.time() < deadline:
            msg = json.loads(self.ws.recv_text())
            if msg.get("id") == mid:
                if "error" in msg:
                    raise RuntimeError("%s -> %s" % (method, msg["error"]))
                return msg.get("result", {})
            if "method" in msg:
                if msg.get("method") in ("Page.frameNavigated", "Page.loadEventFired"):
                    try:
                        url = msg.get("params", {}).get("frame", {}).get("url", "")
                        if msg.get("method") == "Page.frameNavigated":
                            print("[nav] frameNavigated %s" % url, file=sys.stderr)
                        else:
                            print("[nav] loadEventFired", file=sys.stderr)
                    except Exception:
                        pass
                if len(self.events) < 400:
                    self.events.append(msg)
        raise TimeoutError(method)

    def ev(self, expr: str, await_promise: bool = False):
        r = self.call("Runtime.evaluate", {
            "expression": expr, "awaitPromise": await_promise,
            "returnByValue": True, "userGesture": True,
        })
        if "exceptionDetails" in r:
            raise RuntimeError("JS 异常：%s" % json.dumps(r["exceptionDetails"], ensure_ascii=False)[:500])
        return r.get("result", {}).get("value")

    def wait_for(self, expr: str, what: str, timeout: float = 120.0, interval: float = 0.4):
        deadline = time.time() + timeout
        last = None
        while time.time() < deadline:
            try:
                last = self.ev(expr)
            except RuntimeError:
                last = None
            if last:
                return last
            time.sleep(interval)
        raise TimeoutError("等待超时：%s（最后读数 %r）" % (what, last))


# --------------------------------------------------------------------- 驱动
def chrome_ws(debug_port: int, timeout: float = 40.0) -> str:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen("http://127.0.0.1:%d/json/list" % debug_port, timeout=3) as r:
                targets = json.load(r)
            for t in targets:
                if t.get("type") == "page" and t.get("webSocketDebuggerUrl"):
                    return t["webSocketDebuggerUrl"]
        except Exception:
            pass
        time.sleep(0.5)
    raise TimeoutError("等不到 chromium 的 page target（port %d）" % debug_port)


def type_into(cdp: CDP, selector: str, text: str) -> tuple[str, str]:
    """往输入框写值，返回 (实际读回的值, 用了哪种方式)。

    headless 下 `Input.insertText` 常常不落焦点（实测三跑三空），所以三级回退：
    ① insertText；② 逐字 dispatchKeyEvent；③ 原生 setter + input/change 事件。
    第③种对页面来说等价于用户键入（页面只在点按钮时读 `.value`），回执里必须写明用了哪种。
    """
    js_sel = json.dumps(selector)
    read = "(document.querySelector(%s)||{}).value" % js_sel        # 空安全：节点可能被重渲染掉

    def attempt(kind: str) -> bool:
        cdp.ev("(()=>{const el=document.querySelector(%s);if(el)el.value='';return 1})()" % js_sel)
        cdp.ev("(()=>{const el=document.querySelector(%s);if(el)el.focus();return 1})()" % js_sel)
        if kind == "insertText":
            cdp.call("Input.insertText", {"text": text})
        elif kind == "keyEvent":
            for ch in text:
                cdp.call("Input.dispatchKeyEvent",
                         {"type": "keyDown", "text": ch, "unmodifiedText": ch, "key": ch})
                cdp.call("Input.dispatchKeyEvent", {"type": "keyUp", "key": ch})
        else:
            cdp.ev("(()=>{const el=document.querySelector(%s);"
                   "const d=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value');"
                   "d.set.call(el,%s);"
                   "el.dispatchEvent(new Event('input',{bubbles:true}));"
                   "el.dispatchEvent(new Event('change',{bubbles:true}));return 1})()"
                   % (js_sel, json.dumps(text)))
        time.sleep(0.15)
        return (cdp.ev(read) or "") == text

    for kind in ("insertText", "keyEvent", "setter"):
        if attempt(kind):
            return cdp.ev(read), kind
    return (cdp.ev(read) or ""), "failed"


def shot(cdp: CDP, path: Path, clip: dict | None = None) -> None:
    params = {"format": "png"}
    if clip:
        params["clip"] = clip
        params["captureBeyondViewport"] = True
    data = cdp.call("Page.captureScreenshot", params)["data"]
    path.write_bytes(base64.b64decode(data))


# --------------------------------------------------- T-20261122-006 三项检查
def _launch(args):
    profile = Path(os.environ.get("TEMP", ".")) / ("t006_chrome_" + secrets.token_hex(4))
    profile.mkdir(parents=True, exist_ok=True)
    chrome = subprocess.Popen([
        args.chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars",
        "--no-first-run", "--no-default-browser-check", "--disable-extensions",
        "--remote-debugging-port=%d" % args.debug_port,
        "--user-data-dir=%s" % str(profile),
        "--window-size=1600,1500", "about:blank",
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return chrome, profile


def _kill(chrome, profile):
    subprocess.run(["taskkill", "/F", "/PID", str(chrome.pid)], capture_output=True, text=True)
    subprocess.run(["powershell", "-NoProfile", "-Command",
                    "Get-CimInstance Win32_Process -Filter \"Name='chrome.exe'\" | "
                    "Where-Object { $_.CommandLine -like '*%s*' } | "
                    "ForEach-Object { Stop-Process -Id $_.ProcessId -Force }" % profile],
                   capture_output=True, text=True)


def _open_page(cdp, args):
    cdp.call("Page.enable")
    cdp.call("Runtime.enable")
    cdp.call("Emulation.setDeviceMetricsOverride",
             {"width": 1600, "height": 1500, "deviceScaleFactor": 1, "mobile": False})
    cdp.call("Page.navigate", {"url": args.url})
    cdp.wait_for("document.readyState==='complete'", "页面加载")
    cdp.wait_for("typeof (document.querySelector('#imp-go')||{}).onclick==='function'", "脚本就绪")


def _do_import(cdp, args, settle: bool):
    """设文件 + 选体系 + 点开始导入。settle=True 时先等启动 IIFE 跑完（自动打开落定）。"""
    if settle:
        try:
            cdp.wait_for("document.querySelector('#impdlg').classList.contains('on')",
                         "?import=1 自动打开", timeout=15)
        except TimeoutError:
            cdp.ev("(document.querySelector('#btn-import').click(), 1)")
        time.sleep(0.8)
    root = cdp.call("DOM.getDocument", {"depth": -1})["root"]["nodeId"]
    node = cdp.call("DOM.querySelector", {"nodeId": root, "selector": "#imp-file"})["nodeId"]
    cdp.call("DOM.setFileInputFiles", {"files": [str(Path(args.file).resolve())], "nodeId": node})
    cdp.ev("(()=>{const s=document.querySelector('#imp-system');s.value=%s;"
           "s.dispatchEvent(new Event('change'));return 1})()" % json.dumps(args.system))
    cdp.ev("(document.querySelector('#imp-go').click(), 1)")


def check_race(args) -> int:
    """冷启动竞态：启动未完成就点开始导入，随后自动打开对话框不许清空结果。"""
    outdir = Path(args.outdir); outdir.mkdir(parents=True, exist_ok=True)
    chrome, profile = _launch(args)
    log = {"check": "race"}
    try:
        cdp = CDP(chrome_ws(args.debug_port))
        _open_page(cdp, args)
        # 真用户只能看见「开始导入」，所以先自己打开对话框，再在启动 IIFE 末尾那次
        # 自动打开「本来该发生」之前把导入跑完——这才是要复现的竞态。
        cdp.ev("(document.querySelector('#btn-import').click(), 1)")
        time.sleep(0.2)
        log["dlg_opened_early"] = cdp.ev(
            "document.querySelector('#impdlg').classList.contains('on')")
        _do_import(cdp, args, settle=False)          # 故意抢在启动 IIFE 末尾那次自动打开之前
        cdp.wait_for("document.querySelectorAll('#imp-result tbody tr').length>0",
                     "首次导入出清单", timeout=180)
        rows1 = cdp.ev("document.querySelectorAll('#imp-result tbody tr').length")
        state1 = cdp.ev("document.querySelector('#imp-state').textContent")
        log["after_import"] = {"rows": rows1, "state": state1,
                              "imported_flag": cdp.ev("typeof V1_IMPORTED==='undefined'?null:V1_IMPORTED")}
        # 等启动 IIFE 末尾那次自动打开「本来该发生」的时刻过去
        time.sleep(2.5)
        rows2 = cdp.ev("document.querySelectorAll('#imp-result tbody tr').length")
        state2 = cdp.ev("document.querySelector('#imp-state').textContent")
        log["after_auto_open"] = {"rows": rows2, "state": state2,
                                 "dlg_on": cdp.ev("document.querySelector('#impdlg').classList.contains('on')")}
        # 确定性复验：手动补一次「迟到的自动打开」，相当于 IIFE 末尾那行在结果出来后才执行
        cdp.ev("(document.querySelector('#btn-import').click(), 1)")
        time.sleep(0.5)
        rows3 = cdp.ev("document.querySelectorAll('#imp-result tbody tr').length")
        state3 = cdp.ev("document.querySelector('#imp-state').textContent")
        log["after_late_open"] = {"rows": rows3, "state": state3}
        shot(cdp, outdir / "11_冷启动竞态_结果未被清空.png")
        # 对照（证明这条检查真的抓得住回归）：把 handler 换回「无条件清空」的老写法，
        # 同样点一次，结果应当被清成 0 行。若这里也是 5 行，说明检查本身没判住。
        cdp.ev("""(()=>{const b=document.querySelector('#btn-import');
          b.onclick=()=>{document.querySelector('#imp-result').innerHTML='';
            document.querySelector('#imp-state').textContent='';
            document.querySelector('#impdlg').classList.add('on');};return 1})()""")
        cdp.ev("(document.querySelector('#btn-import').click(), 1)")
        time.sleep(0.4)
        rows4 = cdp.ev("document.querySelectorAll('#imp-result tbody tr').length")
        log["control_old_handler"] = {"rows": rows4,
                                      "note": "换回无条件清空的老 handler 后应归 0"}
        (outdir / "log_race.json").write_text(json.dumps(log, ensure_ascii=False, indent=2),
                                              encoding="utf-8")
        ok = (rows2 == rows1 and rows3 == rows1 and state2 == state1 and state3 == state1
              and rows1 > 0 and rows4 == 0)
        print("RACE=%s rows import=%s auto=%s late=%s | CONTROL(老写法)=%s" % (
            "PASS" if ok else "FAIL", rows1, rows2, rows3, rows4))
        return 0 if ok else 1
    finally:
        _kill(chrome, profile)


def check_stack(args) -> int:
    """引导层遮挡：强制把 #welcome 打开，测点必须仍落在导入对话框/清单表上。"""
    outdir = Path(args.outdir); outdir.mkdir(parents=True, exist_ok=True)
    chrome, profile = _launch(args)
    log = {"check": "stack"}
    try:
        cdp = CDP(chrome_ws(args.debug_port))
        _open_page(cdp, args)
        _do_import(cdp, args, settle=True)
        cdp.wait_for("document.querySelectorAll('#imp-result tbody tr').length>0",
                     "导入出清单", timeout=180)
        log["welcome_after_autoclick"] = cdp.ev(
            "document.querySelector('#welcome').classList.contains('on')")
        # 归位到「两者同时打开」的原始场景：把引导层强行打开
        cdp.ev("(document.querySelector('#welcome').classList.add('on'), 1)")
        time.sleep(0.3)
        probe = cdp.ev("""(()=>{
          const at=(el)=>{if(!el)return null;const r=el.getBoundingClientRect();
            const x=r.x+r.width/2, y=r.y+Math.min(r.height/2, 240);
            const hit=document.elementFromPoint(x,y);
            return {inside_dlg: !!(hit && hit.closest('#impdlg')),
                    hit: hit ? (hit.id||hit.className||hit.tagName) : null};};
          return {dlg_z:getComputedStyle(document.querySelector('#impdlg')).zIndex,
                  welcome_z:getComputedStyle(document.querySelector('#welcome')).zIndex,
                  dialog_probe: at(document.querySelector('#impdlg .modal')),
                  table_probe: at(document.querySelector('#imp-result table'))};})()""")
        log["probe"] = probe
        shot(cdp, outdir / "10_引导层压在下面.png")
        (outdir / "log_stack.json").write_text(json.dumps(log, ensure_ascii=False, indent=2),
                                               encoding="utf-8")
        ok = (probe["dialog_probe"]["inside_dlg"] and probe["table_probe"]
              and probe["table_probe"]["inside_dlg"]
              and int(probe["dlg_z"]) > int(probe["welcome_z"]))
        print("STACK=%s dlg_z=%s welcome_z=%s dialog=%s table=%s" % (
            "PASS" if ok else "FAIL", probe["dlg_z"], probe["welcome_z"],
            probe["dialog_probe"], probe["table_probe"]))
        return 0 if ok else 1
    finally:
        _kill(chrome, profile)


CALIBER_FIXTURES = [
    ("A_接口给quantity_caliber", {"quantity_caliber": "按清单量折算（清单量 × 定额含量）"}),
    ("B_接口给qty_basis与对照口径", {
        "qty_basis": "单条·定额含量口径",
        "alt_calibers": [{"label": "按清单量折算", "amount": 19928.70, "note": "文书侧口径"},
                         {"label": "单条·定额含量", "amount": 5246.48}],
    }),
    ("C_接口没给口径字段", {}),
]


def check_caliber(args) -> int:
    """数量口径：接口给什么就显示什么；没给写「未标注·待核实」。用合成响应驱动真实渲染函数。"""
    outdir = Path(args.outdir); outdir.mkdir(parents=True, exist_ok=True)
    chrome, profile = _launch(args)
    log = {"check": "caliber", "variants": []}
    try:
        cdp = CDP(chrome_ws(args.debug_port))
        _open_page(cdp, args)
        _do_import(cdp, args, settle=True)
        cdp.wait_for("document.querySelectorAll('#imp-result tbody tr').length>0",
                     "导入出清单", timeout=180)
        base = cdp.ev("(document.querySelector('.v1-price').click(), 'ok')")
        cdp.wait_for("!!document.querySelector('#v1-price-out tr')", "组价结果", timeout=300)
        log["base"] = base
        base_resp = cdp.ev("window.__lastPrice||null")
        for name, extra in CALIBER_FIXTURES:
            payload = {"bills": [], "unpriced": [], "total": "26354.39",
                       "total_status": "出数（定额价口径）", "status": "待核实",
                       "identity_check": "0.00", "identity_ok": True,
                       "system_id": "jx-2013-2004", "profession": "金属结构制作安装工程",
                       "profession_source": "注释 Trade", "note": "本表为定额价口径，未含材料/机械市场价差"}
            payload.update(extra)
            cdp.ev("(renderV1Price(%s), 1)" % json.dumps(payload, ensure_ascii=False))
            time.sleep(0.3)
            got = cdp.ev("""(()=>{const q=document.querySelector('#v1-quantity');
              const a=document.querySelector('#v1-alt-calibers');
              return {quantity:q?q.innerText:null, alt:a?a.innerText:null,
                      amount:(document.querySelector('#v1-amount')||{}).innerText||null};})()""")
            log["variants"].append({"name": name, "in": extra, "out": got})
            print("[caliber] %-28s %s" % (name, json.dumps(got, ensure_ascii=False)[:220]))
            cdp.ev("document.querySelector('#v1-quantity').scrollIntoView({block:'center'});1")
            time.sleep(0.3)
            shot(cdp, outdir / ("12_数量口径_%s.png" % name))
        (outdir / "log_caliber.json").write_text(json.dumps(log, ensure_ascii=False, indent=2),
                                                encoding="utf-8")
        v = {x["name"]: x["out"] for x in log["variants"]}
        ok = ("按清单量折算（清单量 × 定额含量）" in (v["A_接口给quantity_caliber"]["quantity"] or "")
              and "单条·定额含量口径" in (v["B_接口给qty_basis与对照口径"]["quantity"] or "")
              and "对照口径" in (v["B_接口给qty_basis与对照口径"]["alt"] or "")
              and "19,928.70" in (v["B_接口给qty_basis与对照口径"]["alt"] or "")
              and "未标注·待核实" in (v["C_接口没给口径字段"]["quantity"] or "")
              and v["C_接口没给口径字段"]["alt"] is None)
        print("CALIBER=%s" % ("PASS" if ok else "FAIL"))
        return 0 if ok else 1
    finally:
        _kill(chrome, profile)


def check_export(args) -> int:
    """T-20261123-002：组价结果区导出入口——真点击、真出件、真预览。"""
    outdir = Path(args.outdir); outdir.mkdir(parents=True, exist_ok=True)
    chrome, profile = _launch(args)
    log = {"check": "export"}
    try:
        cdp = CDP(chrome_ws(args.debug_port))
        _open_page(cdp, args)
        _do_import(cdp, args, settle=True)
        cdp.wait_for("document.querySelectorAll('#imp-result tbody tr').length>0",
                     "导入出清单", timeout=180)
        # 样例自带 6 条套法，直接组价；不额外改套法，保证对照口径是样例自己的 A6-29。
        cdp.ev("(document.querySelector('.v1-price').click(), 1)")
        cdp.wait_for("!!document.querySelector('#v1-price-out #v1-export')",
                     "组价结果与导出入口", timeout=300)
        price_qty = cdp.ev("(document.querySelector('#v1-quantity')||{}).innerText||''")
        cdp.ev("document.querySelector('#v1-export').scrollIntoView({block:'center'});1")
        time.sleep(0.3)
        cdp.ev("(document.querySelector('#v1-export').click(), 1)")
        cdp.wait_for("!!document.querySelector('#v1-export-preview')", "导出预览", timeout=300)
        got = cdp.ev("""(()=>{
          const q=(document.querySelector('#v1-quantity')||{}).innerText||'';
          const eq=(document.querySelector('#v1-export-caliber')||{}).innerText||'';
          const same=(document.querySelector('#v1-export-same')||{}).innerText||'';
          const rows=[...document.querySelectorAll('#v1-export-alt tbody tr')].map(tr=>({
            label:tr.getAttribute('data-label'),
            cells:[...tr.querySelectorAll('td')].map(td=>td.innerText.trim())
          }));
          const pathEl=document.querySelector('#v1-export-preview .mono');
          const preview=(document.querySelector('#v1-export-preview')||{}).innerText||'';
          return {price_qty:q, export_qty:eq, same:same, rows:rows,
                  path:pathEl?pathEl.innerText.trim():null,
                  preview_head:preview.split('\\n').slice(0,6)};})()""")
        log.update(got)
        cdp.ev("document.querySelector('#v1-export-preview').scrollIntoView({block:'start'});1")
        time.sleep(0.4)
        shot(cdp, outdir / "20_导出入口与预览.png")
        (outdir / "log_export.json").write_text(json.dumps(log, ensure_ascii=False, indent=2),
                                                encoding="utf-8")
        rows = got["rows"]
        money = lambda s: bool(__import__("re").fullmatch(r"\d{1,3}(,\d{3})*\.\d{2}", s or ""))
        ok = (
            "按清单量折算口径" in (got["price_qty"] or "")
            and "按清单量折算口径" in (got["export_qty"] or "")
            and "一致：是" in (got["same"] or "")
            and len(rows) > 0
            and all(len(r["cells"]) == 4 and "单条/按件口径" in (r["cells"][0] or "")
                    and money(r["cells"][1]) and money(r["cells"][3]) for r in rows)
            and all(not ("5,246.48" in " ".join(r["cells"])
                         and "8,634.87" in " ".join(r["cells"])) for r in rows)
            and got["path"] and Path(got["path"]).is_file()
        )
        print("EXPORT=%s rows=%d path=%s same=%s" % (
            "PASS" if ok else "FAIL", len(rows), got["path"], got["same"]))
        return 0 if ok else 1
    finally:
        _kill(chrome, profile)


def run_checks(args, checks) -> int:
    rc = 0
    for name in checks:
        fn = {"race": check_race, "stack": check_stack, "caliber": check_caliber,
              "export": check_export}.get(name)
        if fn is None:
            print("UNKNOWN_CHECK=%s" % name)
            rc = 2
            continue
        rc = fn(args) or rc
    return rc


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True)
    ap.add_argument("--file", required=True)
    ap.add_argument("--system", default="jx-2013-2004")
    ap.add_argument("--bill", required=True)
    ap.add_argument("--quota-no", default="ZZ-999")
    ap.add_argument("--quota-qty", default="1")
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--chrome", default=CHROME)
    ap.add_argument("--debug-port", type=int, default=9333)
    ap.add_argument("--profile", default="")
    ap.add_argument("--check", nargs="*", default=None,
                    help="race / stack / caliber / export；不给则跑 004 的完整流程（full）")
    args = ap.parse_args(argv)
    if args.check:
        return run_checks(args, args.check)

    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    # 每次跑用独立 profile：共用 profile 时后起的 chrome 会把命令行转给已有实例后自行退出，
    # 结果连到的是上一次的浏览器，端口与页面状态都会错乱（实测踩过）。
    profile = Path(args.profile or (Path(os.environ.get("TEMP", "."))
                                    / ("t004_chrome_" + secrets.token_hex(4))))
    profile.mkdir(parents=True, exist_ok=True)
    log: dict = {"url": args.url, "file": args.file, "profile": str(profile), "steps": []}

    def step(name, **kw):
        log["steps"].append(dict(step=name, **kw))
        print("[step] %-28s %s" % (name, json.dumps(kw, ensure_ascii=False)[:300]))

    chrome = subprocess.Popen([
        args.chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars",
        "--no-first-run", "--no-default-browser-check", "--disable-extensions",
        "--remote-debugging-port=%d" % args.debug_port,
        "--user-data-dir=%s" % str(profile),
        "--window-size=1600,1500", "about:blank",
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    cdp = None
    try:
        cdp = CDP(chrome_ws(args.debug_port))
        cdp.call("Page.enable")
        cdp.call("Runtime.enable")
        cdp.call("Emulation.setDeviceMetricsOverride",
                 {"width": 1600, "height": 1500, "deviceScaleFactor": 1, "mobile": False})
        # headless 下页面默认不算「有焦点」，Input.insertText 会落空；打开焦点仿真才能真键入
        try:
            cdp.call("Emulation.setFocusEmulationEnabled", {"enabled": True})
        except RuntimeError:
            pass
        step("chrome", pid=chrome.pid, debug_port=args.debug_port)

        cdp.call("Page.navigate", {"url": args.url})
        # 注意：`readyState==='complete'` 与「#imp-file 存在」都不能证明脚本跑完了——
        # `#imp-file` 在对话框标记里，早于文件末尾那个 <script>。必须等到事件真的绑上，
        # 否则 .click() 点在一个还没 onclick 的按钮上，什么都不会发生（实测踩过）。
        cdp.wait_for("document.readyState==='complete'", "页面加载")
        cdp.wait_for("typeof (document.querySelector('#imp-go')||{}).onclick==='function'",
                     "导入按钮绑上 onclick")
        # 关键坑：`?import=1` 的自动打开写在启动 IIFE 的**末尾**，要等 loadProjects/loadProject/
        # loadMaterials 等 5 个 await 跑完才执行；它一执行就 `#imp-result.innerHTML=""` 并重新
        # 打开对话框（index.html:1577-1579）。抢在它前面导入，面板会被它清空（实测：
        # 导入完成 0.77s 后 childs 6→0、dlg 变 on）。所以先等自动打开落定再动手。
        try:
            cdp.wait_for("document.querySelector('#impdlg').classList.contains('on')",
                         "?import=1 自动打开对话框", timeout=15)
        except TimeoutError:
            cdp.ev("(document.querySelector('#btn-import').click(), 1)")
        time.sleep(0.8)      # 让启动 IIFE 彻底跑完，别和它的最后一次 DOM 写抢
        # 首屏引导会盖在导入对话框上面（新 profile 没 localStorage 标记），先点「直接进界面」
        if cdp.ev("!!(document.querySelector('#welcome')||{}).classList&&"
                  "document.querySelector('#welcome').classList.contains('on')"):
            cdp.ev("(document.querySelector('#w-close').click(), 1)")
            time.sleep(0.3)
            step("welcome_dismissed", on=cdp.ev(
                "document.querySelector('#welcome').classList.contains('on')"))
        step("navigate", title=cdp.ev("document.title"))

        # 1) 选文件（真 file input）
        root = cdp.call("DOM.getDocument", {"depth": -1})["root"]["nodeId"]
        node = cdp.call("DOM.querySelector", {"nodeId": root, "selector": "#imp-file"})["nodeId"]
        assert node, "找不到 #imp-file"
        cdp.call("DOM.setFileInputFiles", {"files": [str(Path(args.file).resolve())], "nodeId": node})
        step("file_input", value=cdp.ev("document.querySelector('#imp-file').files[0].name"))

        # 2) 选体系
        picked = cdp.ev("(()=>{const s=document.querySelector('#imp-system');"
                        "s.value=%s;s.dispatchEvent(new Event('change'));return s.value})()"
                        % json.dumps(args.system))
        assert picked == args.system, picked
        step("system", value=picked)

        # 3) 开始导入（真点击）。headless 下偶发第一下不生效（实测），所以带判据重试：
        #    判据 = #imp-state 变成「导入中…/导入完成」或清单行出现。
        imported_from = None
        for attempt in range(1, 6):
            if attempt > 1:       # 重试前把文件重新设一遍：files 可能被前一次清掉
                cdp.call("DOM.setFileInputFiles",
                         {"files": [str(Path(args.file).resolve())], "nodeId": node})
            cdp.ev("(document.querySelector('#imp-go').click(), 'clicked')")
            try:
                cdp.wait_for(
                    "(document.querySelector('#imp-state').textContent||'').length>0"
                    " || !!document.querySelector('.v1-add-no')",
                    "导入开始", timeout=8, interval=0.3)
                imported_from = attempt
                break
            except TimeoutError:
                continue
        if imported_from is None:
            diag = cdp.ev(
                "(()=>({state:(document.querySelector('#imp-state')||{}).textContent,"
                " files:(document.querySelector('#imp-file').files||[]).length,"
                " onclick:typeof (document.querySelector('#imp-go')||{}).onclick,"
                " result:(document.querySelector('#imp-result')||{}).innerText,"
                " errs:[...document.querySelectorAll('.errbox')].map(e=>e.innerText),"
                " errhost:(document.querySelector('#errhost')||{}).innerText||'',"
                " jerrs:window.__errs||null,"
                " navs:document.__navs||null,"
                " busy:!!document.querySelector('#imp-go.busy')}))()")
            shot(cdp, outdir / "99_导入未出清单.png")
            step("import_failed", **diag)
            (outdir / "log.json").write_text(json.dumps(log, ensure_ascii=False, indent=2),
                                            encoding="utf-8")
            print("IMPORT_FAILED=%s" % json.dumps(diag, ensure_ascii=False))
            return 2
        try:
            cdp.wait_for("!!document.querySelector('.v1-add-no')", "清单表渲染", timeout=180)
        except TimeoutError:
            diag = cdp.ev(
                "(()=>({state:(document.querySelector('#imp-state')||{}).textContent,"
                " result:(document.querySelector('#imp-result')||{}).innerText,"
                " errs:[...document.querySelectorAll('.errbox')].map(e=>e.innerText),"
                " errhost:(document.querySelector('#errhost')||{}).innerText||'',"
                " jerrs:window.__errs||null, rows:document.querySelectorAll('#imp-result tbody tr').length,"
                " href:location.href, busy:!!document.querySelector('#imp-go.busy')}))()")
            diag["navs"] = [e.get("params", {}).get("frame", {}).get("url")
                            for e in cdp.events if e.get("method") == "Page.frameNavigated"]
            shot(cdp, outdir / "99_导入未出清单.png")
            step("import_render_failed", **diag)
            (outdir / "log.json").write_text(json.dumps(log, ensure_ascii=False, indent=2),
                                            encoding="utf-8")
            print("IMPORT_RENDER_FAILED=%s" % json.dumps(diag, ensure_ascii=False))
            return 2
        bills = cdp.ev("document.querySelectorAll('#imp-result tbody tr').length")
        step("imported", rows=bills, state=cdp.ev("document.querySelector('#imp-state').textContent"))
        shot(cdp, outdir / "01_导入后清单.png")

        # 4) 给指定清单挂一条不存在的定额。
        #    这里**不模拟键入**：headless 下 Input.insertText / dispatchKeyEvent 反复不落焦点
        #    （三跑三空），为了不被输入模拟卡住，直接调页面自己的 `v1PutQuotas()`——那正是
        #    「添加」按钮的 onclick 里调的函数（index.html 的 .v1-add 分支），
        #    网络请求、写库、refreshV1Bills 重渲染全部照原路走。回执里如实写明这一点。
        sel = "tr[data-code='%s']" % args.bill
        if not cdp.ev("!!document.querySelector(%s)" % json.dumps(sel)):
            codes = cdp.ev("[...document.querySelectorAll('#imp-result tbody tr')]"
                           ".map(tr=>tr.getAttribute('data-code'))")
            step("bill_not_found", want=args.bill, have=codes)
            print("BILL_NOT_FOUND want=%s have=%s" % (args.bill, codes))
            return 3

        cdp.ev("(()=>{window.__put='pending';"
               "v1PutQuotas(%s,[{no:%s,qty:%s}])"
               ".then(()=>{window.__put='ok'})"
               ".catch(e=>{window.__put='err:'+((e&&e.message)||e)});return 1})()"
               % (json.dumps(args.bill), json.dumps(args.quota_no),
                  json.dumps(str(args.quota_qty))))
        cdp.wait_for("window.__put!=='pending'", "套法写入返回", timeout=120)
        put_state = cdp.ev("window.__put")
        step("quota_put", bill=args.bill, quota=args.quota_no, state=put_state)
        if not str(put_state).startswith("ok"):
            print("QUOTA_PUT_FAILED %r" % (put_state,))
            return 4
        cdp.wait_for("(document.querySelector(%s)||{}).innerText.indexOf(%s)>=0"
                     % (json.dumps(sel), json.dumps(args.quota_no)),
                     "套法出现在清单行", timeout=120)
        shot(cdp, outdir / "02_挂上不存在定额.png")

        # 5) 组价出数（真点击），等结果区出现标黄行
        cdp.ev("document.querySelector('.v1-price').click(); 'clicked'")
        cdp.wait_for("!!document.querySelector('#v1-price-out tr.v1-unpriced')",
                     "标黄行出现", timeout=300)
        reading = cdp.ev(
            "(()=>{const tr=document.querySelector('#v1-price-out tr.v1-unpriced');"
            "const cs=getComputedStyle(tr);"
            "const tds=[...tr.querySelectorAll('td')].map(td=>td.innerText.trim());"
            "const amt=document.querySelector('#v1-amount');"
            "const q=document.querySelector('#v1-quantity');"
            "const nt=document.querySelector('#v1-note');"
            "return {row_text:tr.innerText.replace(/\\n/g,' | '), td:tds,"
            " bg:cs.backgroundColor, shadow:cs.boxShadow,"
            " amount:amt?amt.innerText.replace(/\\n/g,' '):null,"
            " quantity:q?q.innerText:null, note:nt?nt.innerText:null,"
            " status_line:(document.querySelector('#v1-price-out .card .small')||{}).innerText||null,"
            " unpriced_rows:document.querySelectorAll('#v1-price-out tr.v1-unpriced').length};})()")
        log["reading"] = reading
        step("priced", **{k: v for k, v in reading.items() if k in ("bg", "shadow", "unpriced_rows")})

        # 6) 截图：结果区（视口）+ 标黄行（元素裁剪）
        cdp.ev("document.querySelector('#v1-price-out').scrollIntoView({block:'start'});1")
        time.sleep(0.6)
        shot(cdp, outdir / "03_组价结果_标黄.png")
        box = cdp.ev("(()=>{const r=document.querySelector('#v1-price-out tr.v1-unpriced')"
                     ".getBoundingClientRect();return {x:r.x,y:r.y,width:r.width,height:r.height};})()")
        if box and box["width"] > 0:
            pad = 6
            shot(cdp, outdir / "04_标黄行元素.png", clip={
                "x": max(0, box["x"] - pad), "y": max(0, box["y"] - pad),
                "width": box["width"] + 2 * pad, "height": box["height"] + 2 * pad, "scale": 2,
            })
        cdp.ev("document.querySelector('#v1-amount').scrollIntoView({block:'center'});1")
        time.sleep(0.4)
        shot(cdp, outdir / "05_金额与口径.png")
        (outdir / "log.json").write_text(json.dumps(log, ensure_ascii=False, indent=2), encoding="utf-8")

        ok = (reading.get("unpriced_rows", 0) >= 1
              and "未取到价" in (reading.get("row_text") or ""))
        print("VISUAL=%s bg=%s rows=%d" % ("PASS" if ok else "FAIL",
                                           reading.get("bg"), reading.get("unpriced_rows", 0)))
        return 0 if ok else 1
    finally:
        if cdp:
            cdp.ws.close()
        # chrome.exe 的启动器会自己退出、浏览器留在后台，terminate 杀不到它：
        # 按本次专用 profile 精确收尸，绝不碰用户自己的浏览器。
        subprocess.run(["taskkill", "/F", "/PID", str(chrome.pid)],
                       capture_output=True, text=True)
        subprocess.run(["powershell", "-NoProfile", "-Command",
                        "Get-CimInstance Win32_Process -Filter \"Name='chrome.exe'\" | "
                        "Where-Object { $_.CommandLine -like '*%s*' } | "
                        "ForEach-Object { Stop-Process -Id $_.ProcessId -Force }" % profile],
                       capture_output=True, text=True)


if __name__ == "__main__":
    sys.exit(main())
