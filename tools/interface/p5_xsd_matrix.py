# -*- coding: utf-8 -*-
"""P5-B：对 out\\jx_interface\\xsd 下全部 XSD 逐个生成最小合法实例并离线校验，出版本矩阵。

产物：out\\jx_interface\\gen\\xsd_matrix.json + 每套一份 <版本>.min.xml
"""
import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lxml import etree  # noqa: E402

import p5_gen_minimal as base  # noqa: E402

ROOT = r"D:\dsh\计价软件"
XSDDIR = os.path.join(ROOT, "out", "jx_interface", "xsd")
OUTDIR = os.path.join(ROOT, "out", "jx_interface", "gen")


def ver_key(fn):
    if "V4.0" in fn:
        return "V4.0"
    for v in ("V3.5", "V3.4", "V3.3", "V3.2", "V3.0", "V2.2", "2.0", "1.6"):
        if v in fn:
            return v
    return "人防" if "人防" in fn else fn


def main():
    os.makedirs(OUTDIR, exist_ok=True)
    rows = []
    for fn in sorted(os.listdir(XSDDIR)):
        if not fn.lower().endswith(".xsd"):
            continue
        path = os.path.join(XSDDIR, fn)
        key = ver_key(fn)
        row = {"版本键": key, "文件": fn, "bytes": os.path.getsize(path),
               "sha256": hashlib.sha256(open(path, "rb").read()).hexdigest().upper()}
        try:
            gen = base.Gen(path)
            roots = ["清单计价文件"] if "清单计价文件" in gen.elems else list(gen.elems.keys())
            row["根元素"] = roots
            row["根实例"] = []
            schema = etree.XMLSchema(etree.parse(path))
            for rname in roots:
                root = gen.build(rname)
                fp = os.path.join(OUTDIR, "%s.%s.min.xml" % (key, rname))
                etree.ElementTree(root).write(fp, encoding="utf-8", xml_declaration=True, pretty_print=True)
                ok = schema.validate(etree.parse(fp))
                errs = [{"line": e.line, "message": e.message} for e in schema.error_log][:5]
                row["根实例"].append({"根": rname, "文件": fp, "xml_bytes": os.path.getsize(fp),
                                    "元素数": base.stats(root)["elements"],
                                    "schema_valid": bool(ok), "errors": errs})
            root0 = gen.build(roots[0])
            row["根属性"] = dict(root0.attrib)
            row["文件类型"] = (root0.findtext("文件类型") or "")
            row["元素数"] = sum(r["元素数"] for r in row["根实例"])
            row["complexType"] = gen.xsd_type_counts["complexType"]
            row["simpleType"] = gen.xsd_type_counts["simpleType"]
            row["schema_valid"] = all(r["schema_valid"] for r in row["根实例"])
            row["errors"] = [e for r in row["根实例"] for e in r["errors"]][:5]
        except Exception as e:  # 生成/校验异常也要留痕
            row["schema_valid"] = False
            row["errors"] = [{"line": 0, "message": "%s: %s" % (type(e).__name__, e)}]
        rows.append(row)

    rep = {"xsd_dir": XSDDIR, "count": len(rows),
           "valid": sum(1 for r in rows if r.get("schema_valid")), "rows": rows}
    jp = os.path.join(OUTDIR, "xsd_matrix.json")
    with open(jp, "w", encoding="utf-8") as f:
        json.dump(rep, f, ensure_ascii=False, indent=1)
    print("count=%d valid=%d -> %s" % (rep["count"], rep["valid"], jp))
    for r in rows:
        ra = r.get("根属性") or {}
        print("%-6s %-6s 清单规范=%-8s 规范版本=%-6s 元素=%-5s 校验=%s %s" % (
            r["版本键"], r.get("文件类型", ""), ra.get("清单规范", ""),
            ra.get("规范版本", ""), r.get("元素数", "-"),
            "PASS" if r.get("schema_valid") else "FAIL",
            "" if r.get("schema_valid") else json.dumps(r.get("errors"), ensure_ascii=False)[:160]))
    return 0 if rep["valid"] == rep["count"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
