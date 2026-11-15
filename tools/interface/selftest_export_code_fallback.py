# -*- coding: utf-8 -*-
"""导出侧「项目编码兜底」自测（QA L4-02 回归，计价引擎侧）。

场景：库内 `other_item.seq` 可能是表尾说明行（如「注：材料（工程设备）暂估单价进入
清单项目综合单价，此处不汇总。」），中文/超长字符不满足 V3.5「项目编码」20 字符规则。
要求：导出不得因此失败或丢行——伪行编���兜底为 `QT-<序号>`，原文进备注；正常行编码不变；
XML schema PASS；行数与金额不变（伪行金额 0）。

复现：python tools\\interface\\selftest_export_code_fallback.py   # exit 0 = PASS
"""
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile

WS = r"D:\dsh\计价软件"
PY = r"D:\工作\audit\.venv\Scripts\python.exe"
CLI = os.path.join(WS, "tools", "cli.py")
SRC = os.path.join(WS, "out", "real_heshenglu")
ENV = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
CODE_OK = re.compile(r"^[0-9A-Za-z.\-]{1,20}$")


def main():
    if not os.path.exists(os.path.join(SRC, "project.db")):
        print("SKIP 缺示例工程 out\\real_heshenglu\\project.db（先跑 tools\\real_heshenglu_check.py）")
        return 0
    base = tempfile.mkdtemp(prefix="jx_expcode_")
    dst = os.path.join(base, "proj")
    try:
        shutil.copytree(SRC, dst)
        outd = os.path.join(dst, "out")
        if os.path.isdir(outd):
            shutil.rmtree(outd)
        db = os.path.join(dst, "project.db")
        con = sqlite3.connect(db)
        con.execute("delete from other_item")
        for i in range(1, 9):
            con.execute("insert into other_item(seq,name,amount,src) values(?,?,?,?)",
                        (str(i), "测试项%d" % i, 0, "selftest"))
        con.execute("insert into other_item(seq,name,amount,src) values(?,?,?,?)",
                    ("注：材料（工程设备）暂估单价进入清单项目综合单价，此处不汇总。",
                     "", 0, "selftest"))
        con.commit()
        con.close()

        r = subprocess.run([PY, CLI, "export-xml", "--dir", dst],
                           capture_output=True, timeout=600, env=ENV)
        out = (r.stdout + r.stderr).decode("utf-8", "replace")
        xml = os.path.join(outd, "电子标书_V3.5.xml")
        ok = r.returncode == 0 and "schema=PASS" in out and os.path.exists(xml)
        codes, bad, note_ok, amt = [], [], False, None
        if ok:
            s = open(xml, encoding="utf-8").read()
            codes = re.findall(r"<项目编码>(QT-[^<]*)</项目编码>", s)
            bad = [c for c in codes if not CODE_OK.match(c)]
            note_ok = "原序号原文" in s and "此处不汇总" in s
            con = sqlite3.connect(db)
            amt = con.execute("select round(sum(amount),2) from other_item").fetchone()[0]
            con.close()
            ok = (not bad and note_ok
                  and codes == ["QT-%d" % i for i in range(1, 10)]
                  and amt == 0)
        print("EXPORT rc=%s schema=%s codes=%s 非法=%d 原文进备注=%s sum=%s"
              % (r.returncode, "PASS" if "schema=PASS" in out else "FAIL",
                 codes, len(bad), note_ok, amt))
        print("EXPORT_CODE_FALLBACK_SELFTEST=%s" % ("PASS" if ok else "FAIL"))
        return 0 if ok else 1
    finally:
        shutil.rmtree(base, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
