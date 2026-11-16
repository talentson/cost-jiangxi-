# -*- coding: utf-8 -*-
"""计税门禁 + 无合成回退 自测（Chief 2026-11-09 漏测组合：空项目 + 未确认）。

覆盖：
  1) 空项目 + 未确认 → export-xml 应 exit 1（TAX_UNCONFIRMED），不得产生 XML
  2) 空项目 + 已确认 → export-xml 应 exit 2（项目无清单项），不得产生 XML
  3) 有清单 + 未确认 → export-xml 应 exit 1，不得产生 XML
  4) 有清单 + 已确认 → export-xml 应 exit 0，XML 存在且 schema PASS
  5) 空目录 + --demo → 显式生成「演示合成」XML（允许）
  6) p5_from_project.py 直接调用于空项目 → exit 2
  7) report 未确认 → exit 1（空项目也会挡，不再受清单数影响）
  8~14) 缺源即拒出（删五类费用源之一 → exit 2、不写 fee_result、不出 total/XML/报表）
  15) 脏序号兜底：other_item 表尾说明行不得拼进 项目编码（V3.5 maxLength=20）

复现：python tools\\gate_selftest.py
"""
import datetime
import os
import re
import shutil
import sqlite3
import subprocess
import sys

WS = r"D:\dsh\计价软件"
PY = r"D:\工作\audit\.venv\Scripts\python.exe"
CLI = os.path.join(WS, "tools", "cli.py")
P5F = os.path.join(WS, "tools", "interface", "p5_from_project.py")
CSV = os.path.join(WS, "tools", "cli_sample", "清单与组价样例.csv")

ENV = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")


def run(args):
    r = subprocess.run([PY, CLI] + args, capture_output=True, timeout=600, env=ENV)
    return r.returncode, r.stdout.decode("utf-8", "replace") + r.stderr.decode("utf-8", "replace")


def run_script(script, args):
    r = subprocess.run([PY, script] + args, capture_output=True, timeout=600, env=ENV)
    return r.returncode, r.stdout.decode("utf-8", "replace") + r.stderr.decode("utf-8", "replace")


def xmls(d):
    out = os.path.join(d, "out")
    return [f for f in os.listdir(out) if f.endswith(".xml")] if os.path.isdir(out) else []


def main():
    base = os.path.join(WS, "out", "_gatetest_" +
                        datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    os.makedirs(base, exist_ok=True)
    results = []

    def case(name, fn):
        try:
            ok, detail = fn()
        except Exception as e:
            ok, detail = False, "%s: %s" % (type(e).__name__, e)
        results.append((name, bool(ok), detail))
        print("%-46s %s  %s" % (name, "PASS" if ok else "FAIL", detail))

    # 1) 空项目 + 未确认
    d1 = os.path.join(base, "empty_unconfirmed")
    run(["init", "--dir", d1, "--name", "空项目未确认", "--tax", "简易"])

    def c1():
        rc, out = run(["export-xml", "--dir", d1])
        return (rc == 1 and "TAX_UNCONFIRMED" in out and not xmls(d1),
                "rc=%s xml文件=%s" % (rc, xmls(d1)))
    case("1 空项目+未确认 export-xml → 阻断(1)", c1)

    # 2) 空项目 + 已确认
    d2 = os.path.join(base, "empty_confirmed")
    run(["init", "--dir", d2, "--name", "空项目已确认"])
    run(["confirm-tax", "--dir", d2, "--tax", "一般", "--basis", "自测：合同约定", "--by", "selftest"])

    def c2():
        rc, out = run(["export-xml", "--dir", d2])
        return (rc == 2 and "无清单项" in out and not xmls(d2),
                "rc=%s xml文件=%s" % (rc, xmls(d2)))
    case("2 空项目+已确认 export-xml → exit 2 无XML", c2)

    # 3) 有清单 + 未确认
    d3 = os.path.join(base, "items_unconfirmed")
    run(["init", "--dir", d3, "--name", "有清单未确认"])
    run(["import-csv", "--dir", d3, "--csv", CSV])

    def c3():
        rc, out = run(["export-xml", "--dir", d3])
        return (rc == 1 and "TAX_UNCONFIRMED" in out and not xmls(d3),
                "rc=%s xml文件=%s" % (rc, xmls(d3)))
    case("3 有清单+未确认 export-xml → 阻断(1)", c3)

    # 4) 有清单 + 已确认
    d4 = os.path.join(base, "items_confirmed")
    run(["init", "--dir", d4, "--name", "有清单已确认"])
    run(["import-csv", "--dir", d4, "--csv", CSV])
    run(["confirm-tax", "--dir", d4, "--tax", "一般", "--basis", "自测：合同约定", "--by", "selftest"])

    def c4():
        rc, out = run(["export-xml", "--dir", d4])
        files = xmls(d4)
        # 2026-11-16 断源后：有清单 + 已确认**不够**，还必须有 project_summary 汇总行。
        # import-csv 的样例工程没有汇总行 → 契约要求缺源拒出（1）且不出件。
        # 判据跟着契约走：谁把"缺源也照样出件"放回来，这里红。
        return (rc == 1 and "缺源即拒出" in out and not files,
                "rc=%s files=%s" % (rc, files))
    case("4 有清单+已确认但无汇总行 export-xml → 缺源拒出(1) 无XML", c4)

    # 5) 空目录 + --demo（显式）
    d5 = os.path.join(base, "demo_dir")
    os.makedirs(d5, exist_ok=True)

    def c5():
        rc, out = run(["export-xml", "--dir", d5, "--demo"])
        files = [f for f in xmls(d5) if "演示合成" in f]
        return (rc == 0 and bool(files), "rc=%s files=%s" % (rc, xmls(d5)))
    case("5 空目录+--demo → 演示合成件(显式)", c5)

    # 6) p5_from_project 直接调用于空项目
    def c6():
        rc, out = run_script(P5F, ["--dir", d2])
        return (rc == 2 and "无清单项" in out, "rc=%s" % rc)
    case("6 p5_from_project 空项目 → exit 2", c6)

    # 7) report 未确认（空项目）
    def c7():
        rc, out = run(["report", "--dir", d1])
        return (rc == 1 and "TAX_UNCONFIRMED" in out, "rc=%s" % rc)
    case("7 未确认 report → 阻断(1)", c7)

    # ---- 8~12 缺源即拒出（Chief 2026-11-10 复测：缺源不得当 0 算税基）----
    # 以合盛路真实工程库为母本，删掉五类费用源之一，必须 exit 2、不写 fee_result、不出 total。
    REAL = os.path.join(WS, "out", "real_heshenglu", "project.db")

    def real_case(name, dels, expect):
        d = os.path.join(base, "miss_" + name)
        shutil.copytree(os.path.dirname(REAL), d)
        outd = os.path.join(d, "out")
        if os.path.isdir(outd):
            shutil.rmtree(outd)
        con = sqlite3.connect(os.path.join(d, "project.db"))
        for sql in dels:
            con.execute(sql)
        con.execute("delete from fee_result")      # 验收「不写 fee_result」：从 0 起点
        con.commit()
        before = con.execute("select count(*) from fee_result").fetchone()[0]
        con.close()
        rc, out = run(["fee", "--dir", d, "--mode", "direct"])
        con = sqlite3.connect(os.path.join(d, "project.db"))
        after = con.execute("select count(*) from fee_result").fetchone()[0]
        con.close()
        has_json = os.path.exists(os.path.join(outd, "direct_fee.json"))
        return (rc == 1 and "TOTAL_UNVERIFIED" in out and expect in out
                and "total=" not in out and after == before and not has_json,
                "rc=%s fee_result %d→%d json=%s" % (rc, before, after, has_json))

    # 正样本先回归：新门禁不得误伤真实工程
    def c8():
        d = os.path.join(base, "miss_正样本")
        shutil.copytree(os.path.dirname(REAL), d)
        rc, out = run(["fee", "--dir", d, "--mode", "direct"])
        return (rc == 0 and "total=9699371.21" in out
                and "下浮前=10263884.88" in out
                and "表-04 汇总行：" in out and "缺源即拒出" not in out,
                "rc=%s total=%s" % (rc, "9699371.21" in out))
    case("8 正样本（合盛路）直价 → 下浮后 9,699,371.21", c8)

    def c9():
        return real_case("措施", ["delete from measure_item"], "缺源即拒出")
    case("9 缺源即拒出：删 measure_item（措施）", c9)

    def c10():
        return real_case("总造价", ["delete from project_summary where label like '%工程总造价%'"],
                         "缺源即拒出")
    case("10 缺源即拒出：删表-04 工程总造价行", c10)

    def c11():
        return real_case("税金", ["delete from fee_item where name='税金'"], "缺源即拒出")
    case("11 缺源即拒出：删 fee_item 税金行", c11)

    def c12():
        return real_case("费用全删", ["delete from fee_item"], "缺源即拒出")
    case("12 缺源即拒出：删 fee_item 五行（规费/社保/公积金/排污/税金）", c12)

    def _deleted_copy(tag):
        d = os.path.join(base, "miss_" + tag)
        shutil.copytree(os.path.dirname(REAL), d)
        outd = os.path.join(d, "out")
        if os.path.isdir(outd):
            shutil.rmtree(outd)
        con = sqlite3.connect(os.path.join(d, "project.db"))
        con.execute("delete from fee_item")
        con.commit()
        con.close()
        return d, outd

    def c13():
        d, outd = _deleted_copy("export")
        rc, out = run(["export-xml", "--dir", d])
        xml = [f for f in os.listdir(outd) if f.endswith(".xml")] if os.path.isdir(outd) else []
        return (rc == 1 and "缺源即拒出" in out and not xml,
                "rc=%s xml=%s" % (rc, xml))
    case("13 缺源即拒出：删 fee_item 五行 export-xml → 阻断", c13)

    def c14():
        d, outd = _deleted_copy("report")
        rc, out = run(["report", "--dir", d])
        return (rc == 1 and "REPORT_SOURCE_DRIFT" in out,
                "rc=%s" % rc)
    case("14 缺源即拒出：删 fee_item 五行 report → 拒绝旧报表", c14)

    # ---- 15 导出侧编码兜底（QA 2026-11-11 L4-02）----
    # 表-12 表尾说明行（「注：材料（工程设备）暂估单价…此处不汇总。」）曾被拼成
    # 项目编码 QT-注：…（34 字符），V3.5 子目编码 maxLength=20 → schema FAIL、rc=1。
    # 兜底口径：导出侧只放行 ^[0-9A-Za-z.\-]{1,20}$，不合规退回 QT-{i} 并记 WARN。
    def c15():
        d = os.path.join(base, "dirty_code")
        shutil.copytree(os.path.dirname(REAL), d)
        outd = os.path.join(d, "out")
        if os.path.isdir(outd):
            shutil.rmtree(outd)
        note = "注：材料（工程设备）暂估单价进入清单项目综合单价，此处不汇总。"
        con = sqlite3.connect(os.path.join(d, "project.db"))
        con.execute("delete from other_item where seq like '注%'")
        con.execute("insert into other_item(seq,name,amount,src) values(?,?,?,?)",
                    (note, "", None, "selftest"))
        con.commit()
        con.close()
        rc, out = run(["export-xml", "--dir", d])
        xml = [f for f in os.listdir(outd) if f.endswith(".xml")] if os.path.isdir(outd) else []
        body = open(os.path.join(outd, xml[0]), encoding="utf-8").read() if xml else ""
        ok = (rc == 0 and "schema=PASS" in out and "WARN_CODE_FALLBACK" in out
              and "QT-注" not in body and "QT-1" in body)
        return (ok, "rc=%s schema=%s WARN=%s QT-注=%d" % (
            rc, "PASS" in out and "schema=PASS" in out,
            "WARN_CODE_FALLBACK" in out, body.count("QT-注")))
    case("15 脏序号(表尾说明行) → 编码兜底 QT-{i}", c15)

    bad = [n for n, ok, _ in results if not ok]
    print("\nGATE_SELFTEST_RESULT=%s (%d/%d)" % (
        "FAIL:" + ",".join(bad) if bad else "PASS", len(results) - len(bad), len(results)))
    print("GATE_TEST_DIR=%s" % base)
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
