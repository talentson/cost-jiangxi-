# -*- coding: utf-8 -*-
"""中间键也随族变——按字母含义写死任何一处都会错（Chief 2026-11-19 实测）。

实测（`python tools\\real\\dump_fee_key_meanings.py`）：

    族               I                    J              K               L
    建筑/一般   环保、文明、安全施工费      其他费        增值税（进项税额） 增值税（销项税额）  M=总造价
    建筑/简易   环保、文明、安全施工费      其他费        税金             总造价
    市政/一般   规费                    增值税(进项税额) 增值税(销项税额)   工程造价
    市政/简易   规费                    税金           工程造价
    明挖/一般   增值税（进项税额）         增值税(销项税额) 总造价
    明挖/简易   总造价

⇒ 同一个 `J`：建筑族是「其他费」，市政族是「进项税额」——**含义相反**。
  同一个 `J1`：建筑族是「总承包服务费」，市政族是「材料进项税额」。

本文件的判据防两件事：
  ① 有人按字母含义写死映射（会导致 40+ 组合里大半算错）；
  ② 有人「统一命名」时把这几个字母抹平（会把结构差异当 bug 修）。
"""
import pytest

from tools.engine import fee_program as FP

# 族 → 字母 → 期望行名（去重后按族固定，不看字母含义）
EXPECT = {
    ("建筑工程", "一般计税"): {"I": "环保、文明、安全施工费", "J": "其他费",
                            "K": "增值税（进项税额)", "L": "增值税（销项税额)", "M": "总造价"},
    ("建筑工程", "简易计税"): {"I": "环保、文明、安全施工费", "J": "其他费",
                            "K": "税金", "L": "总造价"},
    ("市政建筑工程", "一般计税"): {"I": "规费", "J": "增值税(进项税额)",
                              "K": "增值税(销项税额)", "L": "工程造价"},
    ("明挖工程", "一般计税"): {"I": "增值税（进项税额)", "J": "增值税（销项税额)", "K": "总造价"},
    ("明挖工程", "简易计税"): {"I": "总造价"},
}


@pytest.mark.parametrize("prof,tax", list(EXPECT))
def test_letter_means_whatever_the_file_says(prof, tax):
    prog = FP.load_program_2004(prof, tax)
    names = {s.code: s.name for s in prog.steps}
    for code, expect in EXPECT[(prof, tax)].items():
        assert names[code] == expect, (prof, tax, code, names.get(code), expect)


def test_J_flips_meaning_between_families():
    """这条单独钉住「J 在建筑族是其他费、在市政族是进项税额」——含义相反，不是同义词。"""
    a = {s.code: s.name for s in FP.load_program_2004("建筑工程", "一般计税").steps}
    b = {s.code: s.name for s in FP.load_program_2004("市政建筑工程", "一般计税").steps}
    assert a["J"] == "其他费"
    assert "进项税额" in b["J"]
    assert a["J"] != b["J"]


def test_sub_key_J1_flips_meaning_too():
    """子键也翻：建筑 J1=总承包服务费，市政 J1=材料进项税额。"""
    a = {s.code: s.name for s in FP.load_program_2004("建筑工程", "一般计税").steps}
    b = {s.code: s.name for s in FP.load_program_2004("市政建筑工程", "一般计税").steps}
    assert a["J1"] == "总承包服务费"
    assert b["J1"] == "其中：材料费"
