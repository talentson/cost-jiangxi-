# -*- coding: utf-8 -*-
"""结论强度机检（G8）：报告里「确定」与「待核实」不许同段落并存。

为什么要有这条：我们踩过最贵的一次错误，是把「比值 1.03005 ≠ 税率」直接写成
「计算错误、少计 660 万」——数字没错，强度错了。报告一旦把「疑似」写成「确定」，
后续所有引用都会继承这个强度，且很难被发现。

三条判据：
  Q1 结论强度混用：同一自然段里既有强断言词，又有弱化标记 → 判混用（列出原句）
  Q2 缺人工确认点：报告必须有「人工确认点 / 需人工确认 / 待补资料」小节，没有则 FAIL
  Q3 缺边界声明：报告必须有「不构成定性 / 不构成审计定性 / 边界」等声明，没有则 FAIL

纪律：
  * 只判**表述强度**，不判结论对错——对错靠金额恒等式与原件核验；
  * 引用他人原文（引号内、`> ` 引用块、代码块）不参与判定，避免把「原文照录」误判成自己的断言；
  * 判的是「同段落并存」，不是「全篇出现」——报告本来就该既有确定事实又有待核实项。
"""
import re

# 强断言词：出现即表示作者在下确定结论
STRONG = re.compile(
    r"(计算错误|属计算错误|属错误|系错误|少计|多计|虚列|虚增|违规|造假|虚假|"
    r"确属|认定|定性为|构成.{0,6}违规|存在.{0,10}(少计|多计|错误))"
)
# 弱化标记：出现即表示作者承认不确定性
WEAK = re.compile(
    r"(待核实|疑似|需人工确认|需确认|无法判定|不能判定|不构成定性|尚待|待补资料|存疑|暂定为)"
)
HUMAN_CONFIRM = re.compile(
    r"(人工确认点|需人工确认|待补资料清单|人工复核点|待核实事项|需核实事项|待核实清单)"
)
BOUNDARY = re.compile(r"(不构成(审计)?定性|不构成定性意见|边界声明|本说明不涉及)")

# Q4：强断言 + 金额，却在同一段里既不引证据、也不弱化 → 结论强度待复核
MONEY = re.compile(r"(\d[\d,]{4,}(\.\d+)?\s*(元|万元|万))")
# 「证据」必须是可回查的定位，不是表名：写「表-04」不算证据（历史错误原句就写了表-04）
EVIDENCE = re.compile(
    r"(源表|原件|\.xlsx|\.xls|\.db|\.pdf|\.docx|python\s|tools\\|〔\d{4}〕|"
    r"第\s*\d+\s*行|!表-|!【|见\s*out\\|证据：)"
)

# 引号内的内容是「引用别人的话」，不算作者的断言——更正/撤销类文件必须能正常通过
QUOTED_SPAN = re.compile(r"[「『“\"][^」』”\"]{1,300}[」』”\"]")

QUOTE_LINE = re.compile(r"^\s{0,3}(>|\||```|    )")

# 否定句不是断言：「不是少计的税金」「并非计算错误」——不先中和会把撤销句判成错误
NEG = re.compile(r"(不是|并非|不属于|非|不得|不能|无)\s*(少计|多计|计算错误|属计算错误|违规|虚假|错误)")


def _strip_quotes(para):
    return QUOTED_SPAN.sub("〔引用〕", para)


def _neutralize_negation(para):
    return NEG.sub("〔否定〕", para)


def _paragraphs(text):
    """按空行切自然段，剔除引用块/表格/代码块里的行（那是别人的话，不是作者的断言）。"""
    paras, buf = [], []
    for raw in text.splitlines():
        if QUOTE_LINE.match(raw):
            if buf:
                paras.append("\n".join(buf))
                buf = []
            continue
        if not raw.strip():
            if buf:
                paras.append("\n".join(buf))
                buf = []
            continue
        buf.append(raw)
    if buf:
        paras.append("\n".join(buf))
    return paras


def check_text(text, name="(text)"):
    """返回 {混用, 强度待复核, 有确认点, 有边界, 通过}。"""
    paras = [_neutralize_negation(_strip_quotes(p)) for p in _paragraphs(text or "")]
    mixed, over = [], []
    for p in paras:
        s, w = STRONG.search(p), WEAK.search(p)
        if s and w:
            mixed.append({"强断言": s.group(0), "弱化": w.group(0),
                          "原句": re.sub(r"\s+", " ", p).strip()[:160]})
        elif s and MONEY.search(p) and not EVIDENCE.search(p):
            over.append({"强断言": s.group(0), "金额": MONEY.search(p).group(0),
                         "原句": re.sub(r"\s+", " ", p).strip()[:160]})
    has_hc = bool(HUMAN_CONFIRM.search(text or ""))
    has_bd = bool(BOUNDARY.search(text or ""))
    return {
        "文件": name,
        "段落数": len(paras),
        "强度混用": mixed,
        "混用数": len(mixed),
        "强度待复核": over,
        "待复核数": len(over),
        "有确认点": has_hc,
        "有边界声明": has_bd,
        "通过": (not mixed) and (not over) and has_hc and has_bd,
    }


def flags(res):
    out = []
    for m in res["强度混用"]:
        out.append("Q1 结论强度混用：同一段落既有「%s」又有「%s」——原句：%s"
                   % (m["强断言"], m["弱化"], m["原句"]))
    for m in res["强度待复核"]:
        out.append("Q4 强断言未附证据：「%s」+ 金额 %s，同段无源表/文号/命令依据，也未弱化——原句：%s"
                   % (m["强断言"], m["金额"], m["原句"]))
    if not res["有确认点"]:
        out.append("Q2 缺人工确认点小节（须写明哪些事项需人工判断）")
    if not res["有边界声明"]:
        out.append("Q3 缺边界声明（须写明「不构成定性 / 本说明不涉及什么」）")
    return out


def check_file(path):
    with open(path, encoding="utf-8") as f:
        return check_text(f.read(), path)
