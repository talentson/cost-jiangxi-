# -*- coding: utf-8 -*-
"""G1 工作表类型注册表门禁自测。

用法：
    python tools\\engine\\selftest_sheet_registry.py
退出码：0=全部通过；1=有断言失败；2=素材缺失。

断言：
  T1 分类：6 类模板工作表名 + 4 条纯列指纹，共 12 例判定正确
  T2 段判定：中文序号可剥离；表-08 型混合表里裸「措施项目」→ 单价措施；「措施项目合计」不算段
  T3 真实件 合盛路：58 行、合计 9,083,195.18、全部落在分部分项段
  T4 真实件 滨江西路：分部分项段 = 表-04「一」13,403,160.26；单价措施段 = 表-04「二」39,298.02
  T5 真实件 13 本：逐本「分部分项段合计」== 表-04「一」（这是 G1 的最终判据）
  T6 反证 表-09 人材机不得进 boq（项目级：boq=0、resources=81）
  T7 反证 单价措施与总价措施的金额字段不同名（防止再被合并成一个「措施」）
"""
import glob
import importlib.util
import os
import sys
from decimal import Decimal

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ENG = os.path.join(WS, "tools", "engine")
REAL = os.path.join(WS, "tools", "real")
sys.path.insert(0, ENG)
sys.path.insert(0, REAL)

import sheet_registry as sr  # noqa: E402

_spec = importlib.util.spec_from_file_location("boq_xlsx", os.path.join(ENG, "boq_xlsx.py"))
bx = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bx)

import template_adapter as ta  # noqa: E402

ROOT = os.path.join(WS, "samples", "白改黑", "高新区航空小镇基础设施一期工程（结算审核）",
                    "白改黑道路及梧桐大道附属")
PROJ = os.path.join(WS, "samples", "白改黑", "高新区航空小镇基础设施一期工程（结算审核）",
                    "高新区航空小镇基础设施一期工程（审核）.xlsx")

FAILS = []


def chk(name, got, want):
    ok = got == want
    print("  %-4s %-50s got=%s want=%s" % ("PASS" if ok else "FAIL", name, got, want))
    if not ok:
        FAILS.append(name)


def q2(x):
    return Decimal(str(x)).quantize(Decimal("0.01"))


def by_kind(res, kind):
    return [x for x in res["boq"] if x["kind"] == kind]


def main():
    print("=== T1 分类（表名 + 列指纹）===")
    cases = [
        ("表-04 单位工程招标控制价汇总表", {}, sr.KIND_SUMMARY),
        ("表-08 分部分项工程和单价措施项目清单与计价表",
         dict(code=1, qty=2, price=3, amount=4, name=5), sr.KIND_BOQ_MIXED),
        ("F.1.1 分部分项工程量清单", dict(code=1, qty=2, price=3, amount=4), sr.KIND_BOQ),
        ("F.1.2 单价措施项目清单", dict(code=1, qty=2, price=3, amount=4), sr.KIND_UNIT_MEASURE),
        ("F.4 总价措施项目清单", dict(code=1, base=2, rate=3, amount=4), sr.KIND_LUMP_MEASURE),
        ("G.1 其他项目清单", dict(name=1, amount=2), sr.KIND_OTHER),
        ("H 规费税金", dict(name=1, amount=2), sr.KIND_FEE_TAX),
        ("L.1 发包人提供材料", dict(name=1, amount=2), sr.KIND_OWNER_MAT),
    ]
    for title, cols, want in cases:
        chk("表名 %s" % title[:26], sr.classify_sheet(title, cols)[0], want)
    fp = [
        ("指纹 编码+量+价+合价", dict(code=1, qty=2, price=3, amount=4), sr.KIND_BOQ),
        ("指纹 基数/费率+金额无工程量", dict(name=1, base=2, rate=3, amount=4), sr.KIND_LUMP_MEASURE),
        ("指纹 量+价+合价无编码", dict(name=1, qty=2, price=3, amount=4), sr.KIND_RESOURCE),
        ("指纹 名称+金额无工程量", dict(name=1, amount=2), sr.KIND_SUMMARY),
    ]
    for name, cols, want in fp:
        chk(name, sr.classify_sheet("Sheet1", cols)[0], want)

    print("\n=== T2 段判定 ===")
    chk("「二 分部分项工程」剥号后判分部",
        sr.classify_section("二 分部分项工程", sr.KIND_BOQ_MIXED), sr.KIND_BOQ)
    chk("「三 单价措施项目清单」",
        sr.classify_section("三 单价措施项目清单", sr.KIND_BOQ_MIXED), sr.KIND_UNIT_MEASURE)
    chk("「四 总价措施项目清单」",
        sr.classify_section("四 总价措施项目清单", None), sr.KIND_LUMP_MEASURE)
    chk("裸「措施项目」在表-08 型 → 单价措施（滨江西路实况）",
        sr.classify_section("措施项目", sr.KIND_BOQ_MIXED), sr.KIND_UNIT_MEASURE)
    chk("裸「措施项目」在非混合表 → 不判",
        sr.classify_section("措施项目", sr.KIND_BOQ), None)
    chk("「单价措施合计」不是段标题",
        sr.classify_section("单价措施合计", sr.KIND_BOQ_MIXED), None)
    chk("「分部分项合计」不是段标题",
        sr.classify_section("分部分项合计", sr.KIND_BOQ_MIXED), None)

    print("\n=== T3 合盛路（无单价措施段的基准本）===")
    hs = bx.parse(os.path.join(ROOT, "合盛路", "合盛路.xlsx"))
    chk("行数", len(hs["boq"]), 58)
    chk("合计", q2(hs["checks"]["sum_amount"]), Decimal("9083195.18"))
    chk("全部落在分部分项段", len(by_kind(hs, sr.KIND_BOQ)), 58)
    chk("单价措施段空", len(by_kind(hs, sr.KIND_UNIT_MEASURE)), 0)
    chk("三条硬校验通过", hs["ok"], True)
    chk("每条带分部定位", all(x.get("division") is not None for x in hs["boq"]), True)

    print("\n=== T4 滨江西路（唯一含单价措施段的真实本）===")
    bj = bx.parse(os.path.join(ROOT, "滨江西路", "滨江西路.xlsx"))
    s_boq = sum(q2(x["amount"] or 0) for x in by_kind(bj, sr.KIND_BOQ))
    s_msr = sum(q2(x["amount"] or 0) for x in by_kind(bj, sr.KIND_UNIT_MEASURE))
    chk("分部分项段合计 = 表-04「一」", s_boq, Decimal("13403160.26"))
    chk("单价措施段合计 = 表-04「二」", s_msr, Decimal("39298.02"))
    chk("单价措施行数 > 0", len(by_kind(bj, sr.KIND_UNIT_MEASURE)) > 0, True)
    chk("合计行口径对齐后 ok", bj["ok"], True)

    print("\n=== T5 13 本：分部分项段合计 == 表-04「一」 ===")
    files = sorted(glob.glob(os.path.join(ROOT, "**", "*.xlsx"), recursive=True))
    n_ok = 0
    n_all = 0
    for p in files:
        res = bx.parse(p)
        if not res["boq"]:
            continue
        n_all += 1
        s = sum(q2(x["amount"] or 0) for x in by_kind(res, sr.KIND_BOQ))
        # 表-04「一」
        import openpyxl
        wb = openpyxl.load_workbook(p, data_only=True, read_only=True)
        try:
            t04, present = ta.read_t04(ta._sheet(wb, "表-04"))
        finally:
            wb.close()
        want = t04.get("一")
        ok = want is not None and abs(s - want) <= Decimal("0.02")
        if not ok:
            print("    FAIL %-14s 段=%s 表-04=%s" % (os.path.basename(p), s, want))
        n_ok += 1 if ok else 0
    chk("13 本逐本一致", "%d/%d" % (n_ok, n_all), "13/13")

    print("\n=== T6 反证：表-09 人材机不得进 boq ===")
    if os.path.isfile(PROJ):
        pr = bx.parse(PROJ)
        chk("项目级 boq 行数", len(pr["boq"]), 0)
        chk("项目级 resources 行数", len(pr["resources"]), 81)
        chk("项目级 boq 合计不被材料价差污染", pr["checks"]["sum_amount"], 0)
    else:
        print("    跳过：项目级素材不存在")

    print("\n=== T7 反证：两类措施的金额字段必须分开 ===")
    chk("单价措施字段", sr.amount_field(sr.KIND_UNIT_MEASURE), "measure_unit_price_amount")
    chk("总价措施字段", sr.amount_field(sr.KIND_LUMP_MEASURE), "measure_lump_sum_amount")
    chk("两者不同", sr.amount_field(sr.KIND_UNIT_MEASURE) != sr.amount_field(sr.KIND_LUMP_MEASURE), True)

    print("\n=== T8 大型文件三级策略（合成工作簿）===")
    from openpyxl import Workbook
    import tempfile

    def _mk(n_boq, path):
        wb = Workbook()
        wb.remove(wb.active)
        for i in range(n_boq):
            ws = wb.create_sheet("表-08-%02d 分部分项" % i)
            ws.append(["序号", "项目编码", "项目名称", "项目特征描述", "计量单位", "工程量", "综合单价", "合价"])
            for r in range(1, 4):
                ws.append([r, "0401%08d" % r, "项%d" % r, "C30 厚10cm", "m2", 10, 100, 1000])
            ws.append(["", "", "分部分项合计", "", "", "", "", 3000])
        wb.save(path)

    import os as _os
    for n_boq, want_scale, want_scope in ((3, "small", False), (8, "medium", False), (20, "large", True)):
        fp = _os.path.join(WS, "_tmp", "_t8_%d.xlsx" % n_boq)
        _os.makedirs(_os.path.dirname(fp), exist_ok=True)
        _mk(n_boq, fp)
        r = bx.parse(fp)
        chk("T8 %d 张表 → scale" % n_boq, r["scale"], want_scale)
        chk("T8 %d 张表 → scope_required" % n_boq, r["scope_required"], want_scope)
        chk("T8 %d 张表 → 索引条数" % n_boq, len(r["sheet_index"]), n_boq)
        ri = bx.parse(fp, index_only=True)
        chk("T8 %d 张表 index_only 不解析明细" % n_boq, ri["checks"]["boq_rows"], 0)
        chk("T8 %d 张表 index_only 仍出索引" % n_boq, len(ri["sheet_index"]), n_boq)
        try:
            _os.remove(fp)
        except OSError:
            pass

    print("\nRESULT=%s 失败%d项" % ("PASS" if not FAILS else "FAIL", len(FAILS)))
    for f in FAILS:
        print("  - %s" % f)
    return 0 if not FAILS else 1


if __name__ == "__main__":
    raise SystemExit(main())
