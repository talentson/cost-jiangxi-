# -*- coding: utf-8 -*-
"""P5-A：从江西电子标书 V4.0 XSD 自动生成「最小合法实例」，证明离线 lxml 校验链路可用。

思路：遍历 XSD 类型定义，按 sequence/choice 只生成 required 元素（minOccurs>0），
属性取 required + fixed/default，简单类型取枚举首值或基类型样例；元素名含「编码/编号」的取唯一序号。
产物：out\\jx_interface\\gen\\minimal_V4.0.xml + minimal_V4.0.json
"""
import hashlib
import json
import os
from collections import Counter

from lxml import etree


def _find_root():
    """发布包可移植：优先 JXJIA_WS，其次由 __file__ 上溯找 out\\jx_interface\\xsd。"""
    env = os.environ.get("JXJIA_WS")
    if env and os.path.isdir(env):
        return env
    here = os.path.dirname(os.path.abspath(__file__))
    cur = os.path.dirname(os.path.dirname(here))
    if os.path.isdir(os.path.join(cur, "out", "jx_interface", "xsd")):
        return cur
    return r"D:\dsh\计价软件"


ROOT = _find_root()
XSD = os.path.join(ROOT, "out", "jx_interface", "xsd",
                   "江西省清单计价文件交换标准V4.0__江西数据交换标准V4.0.xsd")
OUTDIR = os.path.join(ROOT, "out", "jx_interface", "gen")
XS = "http://www.w3.org/2001/XMLSchema"


def q(t):
    return "{%s}%s" % (XS, t)


PRIM = {
    "xs:string": "示例文本", "xs:normalizedString": "示例",
    "xs:decimal": "0", "xs:double": "0", "xs:float": "0",
    "xs:integer": "1", "xs:int": "1", "xs:long": "1", "xs:positiveInteger": "1",
    "xs:nonNegativeInteger": "0", "xs:date": "2026-01-01",
    "xs:dateTime": "2026-01-01T00:00:00", "xs:time": "00:00:00",
    "xs:boolean": "false", "xs:NMTOKEN": "SAMPLE", "xs:anyURI": "http://example.com",
    "xs:token": "示例", "xs:ID": "id1",
}


class Gen(object):
    def __init__(self, xsd_path):
        self.doc = etree.parse(xsd_path)
        self.root = self.doc.getroot()
        self.types, self.attgroups, self.elems = {}, {}, {}
        for child in self.root:
            if child.tag in (q("complexType"), q("simpleType")):
                self.types[child.get("name")] = child
            elif child.tag == q("attributeGroup"):
                self.attgroups[child.get("name")] = child
            elif child.tag == q("element"):
                self.elems[child.get("name")] = child
        self.cnt = 0
        self.cnt_code = 0

    @property
    def xsd_type_counts(self):
        return {
            "complexType": sum(1 for c in self.root if c.tag == q("complexType")),
            "simpleType": sum(1 for c in self.root if c.tag == q("simpleType")),
            "attributeGroup": sum(1 for c in self.root if c.tag == q("attributeGroup")),
            "top_level_element": sum(1 for c in self.root if c.tag == q("element")),
        }

    # ---------- 取值 ----------
    def value(self, tname, elem_name=""):
        st = self.types.get(tname)
        v = self._simple(st, tname)
        if elem_name and ("编码" in elem_name or "编号" in elem_name):
            self.cnt_code += 1
            digits = str(self.cnt_code).zfill(12)
            if v and v.isdigit() and len(v) >= 2 and len(v) != 12:
                digits = str(self.cnt_code).zfill(len(v))
            v = digits
        return v

    def _simple(self, st, tname, depth=0):
        if st is None:
            return PRIM.get(tname, "示例" if tname in (None, "") else "示例")
        if depth > 6:
            return "示例"
        rst = st.find(q("restriction"))
        if rst is not None:
            enums = rst.findall(q("enumeration"))
            if enums:
                return enums[0].get("value")
            base = rst.get("base")
            if base in self.types:
                return self._simple(self.types[base], base, depth + 1)
            pat = rst.find(q("pattern"))
            if pat is not None:
                return self._pattern(pat.get("value"))
            return PRIM.get(base, "示例")
        lst = st.find(q("union"))
        if lst is not None:
            members = lst.get("memberTypes", "").split()
            if members:
                return self._simple(self.types.get(members[0]), members[0], depth + 1)
        return "示例"

    def _pattern(self, pat):
        import re
        m = re.search(r"\\d\{(\d+)\}", pat or "")
        if m:
            return str(1).zfill(int(m.group(1)))
        m = re.search(r"\[0-9\]\{(\d+)\}", pat or "")
        if m:
            return str(1).zfill(int(m.group(1)))
        m = re.search(r"\\d\+", pat or "")
        if m:
            return "1"
        return "示例"

    # ---------- 结构 ----------
    def build(self, root_name=None):
        if root_name is None:
            root_name = "清单计价文件" if "清单计价文件" in self.elems else next(iter(self.elems))
        decl = self.elems[root_name]
        out = etree.Element(root_name)
        self.fill(decl, out, 0)
        return out

    def fill(self, decl, el, depth):
        if depth > 60:
            return
        inline_ct = decl.find(q("complexType"))
        inline_st = decl.find(q("simpleType"))
        if decl.get("fixed") is not None:
            el.text = decl.get("fixed")
            return
        if decl.get("default") is not None:
            el.text = decl.get("default")
            return
        if inline_ct is not None:
            self.apply_complex(inline_ct, el, depth)
            return
        if inline_st is not None:
            el.text = self._simple(inline_st, None)
            return
        t = decl.get("type")
        if t is None:
            return
        tdef = self.types.get(t)
        if tdef is not None and tdef.tag == q("complexType"):
            self.apply_complex(tdef, el, depth)
        else:
            el.text = self.value(t, decl.get("name"))

    def apply_complex(self, ct, el, depth):
        if depth > 60:
            return
        sc = ct.find(q("simpleContent"))
        if sc is not None:
            ext = sc.find(q("extension"))
            if ext is None:
                ext = sc.find(q("restriction"))
            if ext is not None:
                el.text = self.value(ext.get("base"), "")
                for child in ext:
                    if child.tag == q("attribute"):
                        self.set_attr(child, el)
                    elif child.tag == q("attributeGroup"):
                        self.apply_ag(child.get("ref"), el, depth + 1)
            return
        cc = ct.find(q("complexContent"))
        if cc is not None:
            ext = cc.find(q("extension"))
            if ext is None:
                ext = cc.find(q("restriction"))
            if ext is not None:
                base = ext.get("base")
                bct = self.types.get(base)
                if bct is not None and bct.tag == q("complexType"):
                    self.apply_complex(bct, el, depth + 1)
                for child in ext:
                    if child.tag == q("attribute"):
                        self.set_attr(child, el)
                    elif child.tag == q("attributeGroup"):
                        self.apply_ag(child.get("ref"), el, depth + 1)
                    elif child.tag in (q("sequence"), q("choice"), q("all")):
                        self.particle(child, el, depth + 1)
            return
        for child in ct:
            if child.tag in (q("sequence"), q("choice"), q("all")):
                self.particle(child, el, depth + 1)
            elif child.tag == q("attribute"):
                self.set_attr(child, el)
            elif child.tag == q("attributeGroup"):
                self.apply_ag(child.get("ref"), el, depth + 1)

    def apply_ag(self, ref, el, depth):
        ag = self.attgroups.get(ref)
        if ag is None:
            return
        for a in ag:
            if a.tag == q("attribute"):
                self.set_attr(a, el)
            elif a.tag == q("attributeGroup"):
                self.apply_ag(a.get("ref"), el, depth + 1)

    def particle(self, p, parent, depth):
        if depth > 60:
            return
        if p.tag == q("choice"):
            branches = [c for c in p if c.tag in
                        (q("element"), q("sequence"), q("choice"))]
            if not branches:
                return
            pick = branches[0]
            for b in branches:
                if b.get("minOccurs", "1") != "0":
                    pick = b
                    break
            # choice 本身 required 时，即使分支写了 minOccurs=0 也要出一个（否则缺必需子元素）
            if pick.tag == q("element"):
                self.element(pick, parent, depth + 1, force=True)
            else:
                self.particle(pick, parent, depth + 1)
            return
        for c in p:
            if c.tag == q("element"):
                self.element(c, parent, depth + 1)
            elif c.tag in (q("sequence"), q("choice")):
                if c.get("minOccurs", "1") != "0":
                    self.particle(c, parent, depth + 1)
            # xs:any / annotation 跳过（本 schema 里 any 在「其他数据」中 minOccurs=0）

    def element(self, decl, parent, depth, force=False):
        if not force and decl.get("minOccurs", "1") == "0":
            return
        name = decl.get("name")
        if not name:
            return
        try:
            mn = int(decl.get("minOccurs", "1") or 1)
        except ValueError:
            mn = 1
        for _ in range(max(1, mn)):
            e = etree.SubElement(parent, name)
            self.fill(decl, e, depth + 1)

    def set_attr(self, a, el):
        if a.get("use", "optional") != "required":
            return
        name = a.get("name")
        if not name:
            return
        if a.get("fixed") is not None:
            el.set(name, a.get("fixed"))
        elif a.get("default") is not None:
            el.set(name, a.get("default"))
        else:
            inline = a.find(q("simpleType"))
            if inline is not None:
                el.set(name, self._simple(inline, None))
            else:
                el.set(name, self.value(a.get("type"), name))


def stats(root):
    els = list(root.iter())
    names = [e.tag for e in els]
    depth_max = 0
    for e in els:
        d = 0
        p = e
        while p is not None:
            d += 1
            p = p.getparent()
        depth_max = max(depth_max, d)
    return {
        "elements": len(els),
        "distinct_element_names": len(set(names)),
        "attributes": sum(len(e.attrib) for e in els),
        "distinct_attribute_names": len(set(k for e in els for k in e.attrib)),
        "max_depth": depth_max,
        "top_level_children": [c.tag for c in root],
    }


def main():
    os.makedirs(OUTDIR, exist_ok=True)
    gen = Gen(XSD)
    root = gen.build()
    fp = os.path.join(OUTDIR, "minimal_V4.0.xml")
    etree.ElementTree(root).write(fp, encoding="utf-8", xml_declaration=True, pretty_print=True)
    schema = etree.XMLSchema(etree.parse(XSD))
    valid = schema.validate(etree.parse(fp))
    errs = [{"line": e.line, "message": e.message} for e in schema.error_log]
    h = hashlib.sha256(open(XSD, "rb").read()).hexdigest().upper()
    rep = {
        "xsd": XSD, "xsd_sha256": h,
        "generated": fp,
        "xml_bytes": os.path.getsize(fp),
        "schema_valid": bool(valid),
        "error_count": len(errs),
        "errors": errs[:20],
        "stats": stats(root),
        "xsd_type_counts": {
            "complexType": sum(1 for c in gen.root if c.tag == q("complexType")),
            "simpleType": sum(1 for c in gen.root if c.tag == q("simpleType")),
            "attributeGroup": sum(1 for c in gen.root if c.tag == q("attributeGroup")),
            "top_level_element": sum(1 for c in gen.root if c.tag == q("element")),
        },
    }
    jp = os.path.join(OUTDIR, "minimal_V4.0.json")
    with open(jp, "w", encoding="utf-8") as f:
        json.dump(rep, f, ensure_ascii=False, indent=1)
    print(json.dumps(rep, ensure_ascii=False, indent=1))
    return 0 if valid else 1


if __name__ == "__main__":
    raise SystemExit(main())
