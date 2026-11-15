# -*- coding: utf-8 -*-
"""材料价匹配质量门禁自测：每条判据都要有「该红」用例，防止越修越松。

运行：python tools\\real\\selftest_material_match_quality.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from check_material_match_quality import check_rows  # noqa: E402

CASES = [
    # (名称, 行 dict, 期望违规字段, 说明)
    ("短名撞字该红", {"name": "EVA防水板", "info_name": "水", "info_price": "4.45", "unit": "m2"},
     "MQ1", "info「水」是名称子串，长度 1"),
    ("短名非子串更要红", {"name": "中砂", "info_name": "电", "info_price": "1.02", "source_id": "x"},
     "MQ1", "「电」不在「中砂」里，比子串更像撞字（旧版误判为合法）"),
    ("材料名本身就是『电』不算", {"name": "电", "info_name": "电", "info_price": "0.58",
                                "unit": "kW·h", "info_unit": "kw/h", "source_id": "x"},
     None, "同族且 info_name 等于材料名，属正当命中"),
    ("三名以上不算短名", {"name": "HFL-1型耐油防静电底漆", "info_name": "电焊条",
                          "info_price": "6.2", "source_id": "x"},
     None, "「电焊条」3 字，MQ1 不管（由 MQ3 提示）"),

    ("有出处不红", {"name": "柴油", "info_name": "柴油", "info_price": "6.70",
                    "source_id": "147906", "source_line": "id=147906｜p66"},
     None, "带出处"),
    # 2026-11-13 两处纠正的反向用例：这三行必须红，否则口径又被放松
    ("水玻璃混凝土 ← 水 该红", {"name": "水玻璃混凝土", "info_name": "水",
                              "info_price": "4.45", "unit": "m3", "source_id": "x"},
     "MQ1", "单位同量纲但不是整词，水玻璃混凝土不是水"),
    ("电焊条 ← 电 该红", {"name": "电焊条", "info_name": "电", "info_price": "1.02",
                         "unit": "kg", "source_id": "x"},
     "MQ1", "前缀后面是「焊条」不是规格，不能当前缀带规格"),
    ("压制弯头 ← 接头 该红", {"name": "压制弯头 DN50", "info_name": "接头",
                             "info_price": "330", "unit": "", "source_id": "x"},
     "MQ1", "info_name 不在材料名里，比子串更该判撞字"),
    ("碎石10 ← 碎石 合法", {"name": "碎石10", "info_name": "碎石", "info_price": "184",
                           "unit": "m3", "source_id": "x"},
     None, "前缀紧跟数字＝规格"),
    ("自来水 ← 水 合法", {"name": "自来水", "info_name": "水", "info_price": "3.03",
                         "unit": "m3", "source_id": "x"},
     None, "公用事业整词"),    ("水泥32.5 ← 水泥 合法（单位空也算）", {"name": "水泥32.5", "info_name": "水泥",
                                       "info_price": "301", "unit": "", "source_id": "x"},
     None, "信息价名+规格，单位缺失不影响它是同品目"),
    ("圆钢 φ8 ← 圆钢 合法", {"name": "圆钢 φ8", "info_name": "圆钢",
                            "info_price": "4200", "unit": "", "source_id": "x"},
     None, "空格后接规格符"),
    ("氧气胶管 ← 氧气 该红", {"name": "氧气胶管", "info_name": "氧气",
                            "info_price": "6", "unit": "m", "source_id": "x"},
     "MQ1", "余部是「胶管」不是规格"),    ("单位跨族无换算该红", {"name": "焊接钢管", "info_name": "焊接钢管", "info_price": "6580",
                            "unit": "m", "info_unit": "t", "source_id": "x"},
     "MQ4", "m vs t 不同族且无 convert"),
    ("单位跨族有换算不红", {"name": "焊接钢管", "info_name": "焊接钢管", "info_price": "6580",
                            "unit": "m", "info_unit": "t", "source_id": "x",
                            "convert": {"from": "t", "to": "m", "factor": 0.002}},
     None, "已登记换算"),
    ("未匹配不参与判定", {"name": "EVA防水板", "info_name": "水", "info_price": "", "level": "0"},
     None, "没取到价，不做匹配质量判定"),
]


def main():
    ok = bad = 0
    for name, row, expect, why in CASES:
        res = check_rows([row], "selftest")
        got = [k for k in ("MQ1", "MQ2", "MQ4") if res[k]]
        good = (expect is None and not got) or (expect is not None and expect in got)
        ok, bad = (ok + 1, bad) if good else (ok, bad + 1)
        print("  %s %-24s 期望=%-4s 实得=%-10s %s"
              % ("PASS" if good else "FAIL", name, expect or "无",
                 ",".join(got) or "无", "" if good else "← " + why))

    # MQ3 门槛：19 行同价不提示、20 行同价提示
    r19 = [{"name": "n%d" % i, "info_name": "某材料", "info_price": "100",
            "source_id": "x"} for i in range(19)]
    r20 = r19 + [{"name": "n19", "info_name": "某材料", "info_price": "100", "source_id": "x"}]
    c19 = check_rows(r19, "t")["MQ3"]
    c20 = check_rows(r20, "t")["MQ3"]
    for label, got, want in (("MQ3 19 行不提示", c19, 0), ("MQ3 20 行提示", c20, 1)):
        good = got == want
        ok, bad = (ok + 1, bad) if good else (ok, bad + 1)
        print("  %s %-24s 期望=%s 实得=%s" % ("PASS" if good else "FAIL", label, want, got))

    # MQ2 两个场景必须分开：整份来源无出处列 = 格式缺字段（不计违规）；
    # 同份来源里别人有、它没有 = 数据违规。
    a = check_rows([{"name": "柴油", "info_name": "柴油", "info_price": "6.70"}], "t")
    b = check_rows([
        {"name": "柴油", "info_name": "柴油", "info_price": "6.70", "source_id": "1"},
        {"name": "汽油", "info_name": "汽油", "info_price": "9.46"},
    ], "t")
    for label, got, want in (("MQ2 整份无出处列→不计", a["MQ2"], 0),
                             ("MQ2 同份有列它没有→红", b["MQ2"], 1)):
        good = got == want
        ok, bad = (ok + 1, bad) if good else (ok, bad + 1)
        print("  %s %-26s 期望=%s 实得=%s" % ("PASS" if good else "FAIL", label, want, got))

    print("MATCH_QUALITY_SELFTEST=%s %d/%d" % ("PASS" if bad == 0 else "FAIL", ok, ok + bad))
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
