# -*- coding: utf-8 -*-
"""造价资料附件下载与归档：控制价 PDF / 工程量清单 / 综合单价分析表。

- 支持 http(s) 直链（电子卖场 open-doc、院校/政府门户附件）
- 按 地区/年份/类型 命名归档，记录 sha256 与来源 URL（attachments.jsonl）
- 下载即解析：PDF 提取文本与表格，识别「招标控制价汇总表 / 工程量清单 / 人材机价差」
"""
from __future__ import annotations

import hashlib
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
ATT = os.path.join(BASE, "01_原始")
IDX = os.path.join(BASE, "02_官方抓取", "attachments.jsonl")


def _ctx():
    ctx = ssl.create_default_context()
    ctx.options |= getattr(ssl, "OP_LEGACY_SERVER_CONNECT", 0x4)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


def download(url: str, region: str, year: str, kind: str, name: str) -> dict:
    os.makedirs(os.path.join(ATT, region, year, kind), exist_ok=True)
    ext = os.path.splitext(url.split("?")[0])[1].lower() or ".bin"
    safe = re.sub(r"[\\/:*?\"<>|]", "_", name)
    for suf in (".pdf", ".PDF", ".docx", ".doc", ".xlsx", ".zip"):
        if safe.lower().endswith(suf.lower()):
            safe = safe[: -len(suf)]
    safe = safe[:70]
    path = os.path.join(ATT, region, year, kind, "%s%s" % (safe, ext))
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    data = urllib.request.urlopen(req, timeout=40, context=_ctx()).read()
    with open(path, "wb") as fh:
        fh.write(data)
    rec = {"url": url, "path": path, "bytes": len(data),
           "sha256": hashlib.sha256(data).hexdigest()[:16],
           "region": region, "year": year, "kind": kind, "name": name}
    with open(IDX, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


def parse_docx(path: str) -> dict:
    """docx 竞价文件：提取预算金额/最高限价、编制依据、清单说明。"""
    import docx
    d = docx.Document(path)
    text = "\n".join(p.text for p in d.paragraphs if p.text.strip())
    for tb in d.tables:
        for row in tb.rows:
            text += "\n" + " | ".join(c.text.strip() for c in row.cells)
    import re
    out = {"chars": len(text), "budget": None, "basis": [], "has_boq": "工程量清单" in text}
    for kw in ("预算金额", "最高限价", "控制金额", "招标控制价", "工程期望总价"):
        m = re.search(kw + r"[^\d]{0,12}([\d,]+\.?\d*)", text)
        if m:
            out["budget"] = float(m.group(1).replace(",", ""))
            out["budget_kw"] = kw
            break
    for std in ("GB50500", "2017", "费用定额", "信息价", "赣建价"):
        if std in text:
            out["basis"].append(std)
    return out


def parse_pdf(path: str) -> dict:
    import pymupdf
    doc = pymupdf.open(path)
    text = "\n".join(p.get_text() for p in doc)
    out = {"pages": doc.page_count, "chars": len(text), "tables": 0, "total": None,
           "sections": []}
    for kw in ("招标控制价", "单位工程招标控制价汇总表", "分部分项工程量清单",
               "综合单价分析", "人材机价差", "措施项目清单"):
        if kw in text:
            out["sections"].append(kw)
    m = re.search(r"招标控制价\s*[（(]小写[)）]?\s*[:：]?\s*([\d,]+\.?\d*)", text)
    if m:
        out["total"] = float(m.group(1).replace(",", ""))
    else:
        m = re.search(r"([\d,]+\.\d{2})", text)
        if m:
            out["total"] = float(m.group(1).replace(",", ""))
    for page in doc:
        try:
            out["tables"] += len(page.find_tables().tables)
        except Exception:
            continue
    doc.close()
    return out


def main() -> int:
    jobs = [
        ("https://lanyue.jxemall.com/jx-gov-open-doc/1072PT/undefined/360222/2128000000008750/20257/4622f18d-839b-4676-b196-f5b1a58eaaea.docx",
         "景德镇市·浮梁县", "2025", "竞价文件", "浮梁湘湖镇中心幼儿园消防维修改造_竞价文件"),
        ("https://lanyue.jxemall.com/jx-gov-open-doc/1072PT/undefined/360429/2128000000011440/20257/db2f8633-6248-42d6-bed6-3f0b125c7cb5.docx",
         "九江市·湖口县", "2025", "竞价文件", "湖口流泗中学大门安防改造_竞价文件"),
    ]
    for url, region, year, kind, name in jobs:
        try:
            rec = download(url, region, year, kind, name)
            if rec["path"].lower().endswith(".docx"):
                info = parse_docx(rec["path"])
                print("OK %s | %d 字节 | %d 字 | 预算 %s(%s) | 依据 %s | 含清单 %s"
                      % (name, rec["bytes"], info["chars"], info["budget"],
                         info.get("budget_kw", "-"), ",".join(info["basis"][:3]), info["has_boq"]))
            else:
                info = parse_pdf(rec["path"])
                print("OK %s | %d 字节 | %d 页 | 识别：%s | 控制价 %s"
                      % (name, rec["bytes"], info["pages"], ",".join(info["sections"][:3]), info["total"]))
        except Exception as exc:
            print("ERR", name, type(exc).__name__, str(exc)[:70])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
