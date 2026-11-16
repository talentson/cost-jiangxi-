# -*- coding: utf-8 -*-
"""打开广联达工程文件（GBQ4 .xls / 广联达导出 .xlsx）—— 开发期快查。

**权威判据在发布包门禁**（release\\release_selftest.py 的「打开广联达件」四条），本文件只是开发期
快速循环用：不启 LibreOffice、不打包、十几秒出结论。两边判据同源同义，若将来只改一处会漂移，
所以这里只保留"页面/接口能不能用"，包内四条的判据以 make_release.py 的 SELFTEST 为准。

先起服务：uvicorn app:app --app-dir tools\\web --port 8765
再跑：python tools\\web\\selftest_open.py
终态四值：PASS / PASS_WITH_SKIP_NA / INCOMPLETE / FAIL（缺输入 → INCOMPLETE，exit 3）

判据来源：期望值不写死，一律从**文件自身**现算（12 位编码个数 = 解析出的清单条数），
另外单独核对"源件单价/合价列为空时，页面不许把 0.00 当合价"。
"""
import base64
import glob
import io
import json
import os
import sys
import urllib.error
import urllib.request

HERE_DIR = os.path.dirname(os.path.abspath(__file__))
WS_DIR = os.environ.get("JXJIA_WS") or os.path.dirname(os.path.dirname(HERE_DIR))
BASE = "http://127.0.0.1:8765"
OK, BAD, SKIPPED = [], [], []
SKIP_NA, SKIP_UNKNOWN = "na", "unknown"


def post(path, obj, timeout=120):
    data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(BASE + path, data=data, method="POST",
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8"))


def get(path, timeout=30):
    with urllib.request.urlopen(BASE + path, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def chk(name, cond, detail=""):
    (OK if cond else BAD).append(name)
    print("%-52s %s %s" % (name, "PASS" if cond else "FAIL", detail if not cond else ""))


def skip(name, why, kind=SKIP_UNKNOWN):
    SKIPPED.append((name, why, kind))
    print("%-52s %s %s" % (name, "SKIP-" + kind.upper(), why))


def _codes_in_rows(rows):
    """独立数一遍：文件里 12 位（或专业+B 补充码）编码的个数，作为清单条数的期望。"""
    n = 0
    for r in rows:
        for v in r:
            s = str(v or "").strip()
            if len(s) == 12 and s.isdigit():
                n += 1
                break
            if len(s) == 6 and s[:2].isdigit() and s[2:3].upper() == "B" and s[3:].isdigit():
                n += 1
                break
    return n


def main():
    sys.path.insert(0, os.path.join(WS_DIR, "tools"))
    sys.path.insert(0, WS_DIR)

    files = sorted(glob.glob(os.path.join(WS_DIR, "out", "gbq4_export", "**", "*.xls"),
                             recursive=True))
    if not files:
        skip("打开 GBQ4 真实件", "out\\gbq4_export 下没有 .xls —— 判不了，不给 PASS")

    try:
        from import_.gbq_xls import read_xls, to_rows
        _have_reader = True
    except Exception as e:
        _have_reader = False
        skip("独立数编码个数（期望值来源）", "读不了 gbq_xls：%s" % e)

    for p in files:
        name = os.path.basename(p)
        with open(p, "rb") as f:
            raw = f.read()
        st, d = post("/api/open/gbq", {"name": name, "data_b64": base64.b64encode(raw).decode()})
        if st != 200 or not d.get("ok"):
            chk("打开 %s" % name, False, str(d)[:220])
            continue
        items = d.get("items") or []
        chk("打开 %s：ok 且给出工程树" % name,
            d.get("ok") is True and isinstance(items, list) and len(items) > 0,
            "items=%d" % len(items))
        chk("  %s：表-08 表页识别（type=清单表）" % name,
            any((s.get("type") == "清单表") for s in (d.get("sheets") or [])),
            str(d.get("sheets"))[:200])
        chk("  %s：每条都有 12 位编码 / 名称 / 单位 / 工程量" % name,
            all(len(str(x.get("code") or "")) >= 6 and x.get("name") and x.get("unit")
                and isinstance(x.get("qty"), (int, float)) for x in items),
            str(items[:2])[:220])
        if _have_reader:
            rows, _nr, _nc = to_rows(read_xls(p))
            exp = _codes_in_rows(rows)
            chk("  %s：清单条数 == 文件里编码个数（%d，期望值现算不写死）" % (name, exp),
                len(items) == exp, "解析 %d / 文件 %d" % (len(items), exp))
        # 源件单价/合价列为空时，必须如实报"未填"，不许把 0.00 当合价
        t = d.get("totals") or {}
        chk("  %s：源件合价列为空 → 报未填、Σ合价不是 0.00" % name,
            t.get("amount_missing") == len(items) and t.get("sum_amount") is None,
            "totals=%s" % str(t)[:200])

    # 错误信封：三种坏输入都必须给 {ok:false,error:{code,message,hint}}，且不吐栈
    st, d = post("/api/open/gbq", {"name": "a.doc", "data_b64": base64.b64encode(b"x" * 20).decode()})
    _e = (d or {}).get("error") or {}
    chk("坏扩展名 → 400 + 信封（code/message/hint，无栈）",
        st == 400 and d.get("ok") is False and _e.get("code") and _e.get("message")
        and _e.get("hint") and "Traceback" not in json.dumps(d, ensure_ascii=False),
        str(d)[:200])
    st, d = post("/api/open/gbq",
                 {"name": "fake.xls", "data_b64": base64.b64encode(b"not an ole2 file" * 4).decode()})
    _e = (d or {}).get("error") or {}
    chk("假 .xls（非 OLE2）→ 400 + 信封，不吐 Python 栈",
        st == 400 and d.get("ok") is False and _e.get("code") == "E_GBQ_UNREADABLE"
        and "Traceback" not in json.dumps(d, ensure_ascii=False)
        and "File \"" not in json.dumps(d, ensure_ascii=False),
        str(d)[:220])
    st, d = post("/api/open/gbq", {"name": "a.xls", "data_b64": "!!!not-base64!!!"})
    _e = (d or {}).get("error") or {}
    chk("坏 base64 → 400 + 信封", st == 400 and d.get("ok") is False and bool(_e.get("code")),
        str(d)[:160])

    # 页面侧：面板与入口必须在，且请求走 j() 的信封
    try:
        from urllib.request import urlopen
        with urlopen(BASE + "/", timeout=30) as r:
            html = r.read().decode("utf-8", "replace")
        chk("页面有「打开广联达文件」面板与上传入口",
            'id="gbq-panel"' in html and 'id="gbq-file"' in html and "open/gbq" in html,
            "面板/输入/接口引用缺一")
        chk("页面显示未填金额时用「未填」而不是 0.00",
            "未填" in html, "缺未填文案")
    except Exception as e:
        skip("页面侧检查", "读不到首页：%s" % e)

    print("")
    _unk = [s for s in SKIPPED if s[2] == SKIP_UNKNOWN]
    _na = [s for s in SKIPPED if s[2] == SKIP_NA]
    if BAD:
        status, rc = "FAIL", 1
    elif _unk:
        status, rc = "INCOMPLETE", 3
    elif _na:
        status, rc = "PASS_WITH_SKIP_NA", 0
    else:
        status, rc = "PASS", 0
    print("OPEN_SELFTEST=%s pass=%d fail=%d skip=%d（na %d / unknown %d）"
          % (status, len(OK), len(BAD), len(SKIPPED), len(_na), len(_unk)))
    if BAD:
        print("FAILED: " + ", ".join(BAD))
        for n, w, k in SKIPPED:
            print("  skip[%s] %s —— %s" % (k, n, w))
    return rc


if __name__ == "__main__":
    sys.exit(main())
