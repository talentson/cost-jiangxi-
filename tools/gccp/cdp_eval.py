# -*- coding: utf-8 -*-
"""CDP 小工具：对 GCCP 的 web 页面执行 JS 并打印结果。用法：cdp.py "<js>" """
import json, sys
sys.path.insert(0, r"D:/dsh/计价软件/_pylibs2")
sys.stdout.reconfigure(encoding="utf-8")
import urllib.request, websocket

def page_ws():
    data = json.loads(urllib.request.urlopen("http://127.0.0.1:9222/json", timeout=5).read())
    pages = [p for p in data if p.get("type") == "page"]
    return pages[0]["webSocketDebuggerUrl"], pages[0]

def run(js, timeout=20):
    ws_url, info = page_ws()
    ws = websocket.create_connection(ws_url, timeout=timeout)
    try:
        ws.send(json.dumps({"id": 1, "method": "Runtime.evaluate",
                            "params": {"expression": js, "returnByValue": True,
                                       "awaitPromise": False}}))
        while True:
            msg = json.loads(ws.recv())
            if msg.get("id") == 1:
                return msg
    finally:
        ws.close()

if __name__ == "__main__":
    js = sys.argv[1] if len(sys.argv) > 1 else "document.title"
    print(json.dumps(run(js), ensure_ascii=False)[:2000])
