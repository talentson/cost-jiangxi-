# -*- coding: utf-8 -*-
"""出件级别判据：**看表内金额是否齐全，不看抬头注释的完整度**。

派工依据（Chief 2026-11-16 W4）：
「把『出件级别看金额不看抬头』写成一条判据——别让注释决定正文。」

现场：口径示范件的 2013 表-05 抬头缺 15 槽（合成样例无出件 json，取不到信息价匹配数），
但表内金额本身是齐全的。如果按「抬头缺源 → 整张表降级为试算件」，就等于让注释决定正文。

判据（两条，方向相反，写反都红）：
  ① 金额齐全 → 必须「可出审定件」，**抬头缺多少槽都不影响**
  ② 金额缺源 → 必须「缺源试算件（不出审定件）」，抬头填得再全也不能升

`出件级别` 的判定只允许依赖「金额是否齐全」这一个输入。
"""
LEVEL_OK = "可出审定件"
LEVEL_UNVER = "缺源试算件（不出审定件）"


def expected_level(amounts_complete, head_missing_slots=0):
    """出件级别只由金额是否齐全决定。

    head_missing_slots 是刻意保留但**不参与判定**的入参：让调用方看着它写进来，
    却在实现里明确忽略——比留一句注释更难被误改。
    """
    del head_missing_slots          # 明确不使用：抬头缺源不决定级别
    return LEVEL_OK if amounts_complete else LEVEL_UNVER


def _same_level(declared, want):
    d = str(declared or "").strip()
    if not d:
        return False
    if want == LEVEL_OK:
        # 「可出审定件」不得同时含「不出审定件」
        return d.startswith(LEVEL_OK) and "不出审定件" not in d
    return "缺源试算件" in d or "不出审定件" in d


def check(declared, amounts_complete, head_missing_slots=0, where=""):
    """返回 qa_run 形状：PASS / FAIL。"""
    want = expected_level(amounts_complete, head_missing_slots)
    ok = _same_level(declared, want)
    return {
        "status": "PASS" if ok else "FAIL",
        "detail": ("%s：声明=%r，应得=%r（金额%s，抬头缺 %d 槽）"
                   % (where or "出件级别", declared, want,
                      "齐全" if amounts_complete else "缺源", head_missing_slots)),
        "cmd": "output_level_gate.check(...)",
        "obs": {"declared": declared, "want": want,
                "amounts_complete": bool(amounts_complete),
                "head_missing_slots": head_missing_slots},
    }


if __name__ == "__main__":
    # 自证：四种组合，方向写反都会红
    cases = [
        ("金额齐全 + 抬头缺 15 槽", LEVEL_OK, True, 15, "PASS"),
        ("金额齐全 + 抬头全填", LEVEL_OK, True, 0, "PASS"),
        ("金额缺源 + 抬头全填", LEVEL_UNVER, False, 0, "PASS"),
        ("金额齐全 + 抬头缺 15 槽，却被降级", LEVEL_UNVER, True, 15, "FAIL"),
        ("金额缺源 + 抬头全填，却被升级", LEVEL_OK, False, 0, "FAIL"),
    ]
    bad = 0
    for label, declared, complete, slots, want in cases:
        r = check(declared, complete, slots, where=label)
        flag = "OK " if r["status"] == want else "!! "
        if r["status"] != want:
            bad += 1
        print("%s %-44s %s" % (flag, label, r["status"]))
    print("OUTPUT_LEVEL_SELFTEST=%s 失败=%d" % ("PASS" if not bad else "FAIL", bad))
    raise SystemExit(1 if bad else 0)
