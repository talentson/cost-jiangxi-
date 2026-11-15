# -*- coding: utf-8 -*-
"""项目特征必查字段检查（G4）——市政版。

上游 `boq-check-rules.md` §二给了 19 个专业/项目的必查字段，其中**市政道路 / 市政排水管网 /
市政桥梁 / 市政照明交通**四组正好对上白改黑这类工程，本模块把这几组落成可机检的字段表，
并补上通用构件（土方、混凝土、钢筋、砌体、防水）的必查项。

每条命中输出三件事，缺一不可：
    缺什么（字段名）／为什么影响组价（理由）／本条特征原文（取证）

纪律：
  * 只判「特征描述里有没有写」，不判「写得对不对」，更不判价格；
  * `required=False` 的字段只在有设计要求时才是问题，不计入缺失数；
  * 名称或特征归不到任何构件 → 不判（`未归类`），不硬套字段。
"""
import re

# (字段名, 检测正则, 是否必查, 缺失影响)
def _f(name, rx, why, required=True):
    return {"字段": name, "rx": re.compile(rx), "required": required, "影响": why}


# 构件规则：**名称优先**、特征兜底；数组顺序即优先级（先具体后一般）
SPECIALTY_RULES = [
    {
        "专业": "钢筋",
        "match": re.compile(r"钢筋|型钢|铁件|预埋件"),
        "fields": [
            _f("牌号", r"(HRB\s*\d+|HPB\s*\d+|HRB|HPB|螺纹|圆钢|带肋)", "牌号决定材料单价"),
            _f("直径/规格", r"(Φ\s*\d+|φ\s*\d+|直径\s*\d+|Φ\d+|\d+\s*mm)", "直径决定制安子目与损耗"),
            _f("连接方式", r"(绑扎|焊接|机械连接|直螺纹|套筒)", "连接方式影响人工与套筒材料", required=False),
        ],
    },
    {
        # 拆除类必须排在「道路结构层」和「土方」之前：
        # 实测「拆除路面」特征里写了「弃土点推土机推石蹅」，先匹配土方会误判成土方工程，
        # 进而要求它写「土类别」，而拆除项根本不需要土类别。
        "专业": "拆除",
        "match": re.compile(r"(拆除|凿除|铣刨|破碎|挖除)"),
        "fields": [
            _f("结构层厚度/材质", r"(厚\s*\d+|\d+\s*(cm|mm)|砼|混凝土|沥青|碎石|基层|面层|侧石|管道|井)", "拆除对象与厚度决定定额子目", required=False),
            _f("运距", r"(运距|运输距离|\d+\s*(km|公里))", "运距直接决定运输子目与单价"),
            _f("弃土/去向", r"(弃土|外运|回填|场内|不装车|堆放)", "弃土去向是单独子目", required=False),
        ],
    },
    {
        "专业": "侧石/平石",
        # 名称常写成「安砌侧(平、缘）石」，侧石/平石/缘石 三个词都不连续，必须单列这条形态
        "match": re.compile(r"(侧[（(]?平[、,，]?缘?[）)]?石|侧石|平石|缘石|路缘石|树池|护脚|靠背)"),
        "fields": [
            _f("材质", r"(花岗岩|大理石|混凝土|预制|砖)", "材质决定主材单价与加工费"),
            _f("规格", r"(\d+\s*[×xX*]\s*\d+|规格)", "规格决定成型与安装人工"),
        ],
    },
    {
        "专业": "铺装块料",
        "match": re.compile(r"(块料|铺砌|吸水砖|人行道板|铺装|彩砖|透水砖)"),
        "fields": [
            _f("材质/规格", r"(吸水砖|彩砖|透水砖|花岗岩|混凝土|人行道板|规格|\d+\s*[×xX*]\s*\d+)", "块料材质与规格决定主材价"),
            _f("厚度/结合层", r"(厚\s*\d+|\d+\s*(cm|mm)|结合层|砂浆)", "厚度与结合层做法决定含量"),
        ],
    },
    {
        "专业": "排水管道",
        "match": re.compile(r"(管道|钢管|波纹管|混凝土管|管材|排水管|给水管)"),
        "fields": [
            _f("管材", r"(HDPE|PE|PVC|球墨|混凝土管|钢管|双壁波纹|塑料管|钢筋混凝土管|镀锌)", "管材决定主材价与接口做法"),
            _f("管径", r"(DN\s*\d+|Φ\s*\d+|φ\s*\d+|d\s*\d+|管径)", "管径决定主材与土方量"),
            _f("基础/接口", r"(基础|接口|砂垫层|混凝土基础|承插|热熔|粘接)", "基础与接口做法是单独子目", required=False),
            _f("埋深", r"(埋深|深度|\d+\s*m\s*深)", "埋深影响土方与支护", required=False),
        ],
    },
    {
        "专业": "检查井/雨水口",
        "match": re.compile(r"(检查井|雨水口|井盖|井室|窨井|井筒)"),
        "fields": [
            _f("材质/规格", r"(砖砌|混凝土|钢筋混凝土|球墨|铸铁|复合|Φ\s*\d+|\d+\s*[×xX*]\s*\d+|重型|轻型)", "井的材料与规格决定主材价"),
            _f("井深/尺寸", r"(深\s*\d+|\d+\s*m|尺寸|内径)", "井深决定砌筑与土方量", required=False),
        ],
    },
    {
        "专业": "照明/交通",
        "match": re.compile(r"(灯杆|灯具|路灯|标志|标线|信号|电缆|电线|配管|终端头)"),
        "fields": [
            _f("规格/型号", r"(LED|双臂|单臂|YJV|VV|BV|KVV|RVV|热熔|反光|Φ\s*\d+|\d+\s*m\s*高|\d+\s*W)", "型号规格决定主材单价"),
            _f("基础/管线", r"(基础|预埋|配管|套管|穿线)", "基础与配管是单独子目", required=False),
        ],
    },
    {
        "专业": "模板",
        "match": re.compile(r"模板"),
        "fields": [
            _f("部位", r"(垫层|基础|路面|梁|板|柱|墙|压顶|挡墙|井|盖板)", "部位决定模板子目与支撑方式"),
            _f("材质/支撑", r"(木模|钢模|组合钢|竹胶|支撑)", "材质决定周转与单价", required=False),
        ],
    },
    {
        "专业": "砌体/防水",
        "match": re.compile(r"(砖|砌体|砂浆|防水|卷材|涂膜|找平)"),
        "fields": [
            _f("材料/强度", r"(MU\d+|M\d+|SBS|聚氨酯|水泥砂浆|强度等级|标号)", "材料与强度决定配合比与主材"),
            _f("厚度/道数", r"(厚\s*\d+|\d+\s*(cm|mm)|道数|\d+\s*遍)", "厚度与道数直接决定含量", required=False),
        ],
    },
    {
        # 沥青混凝土必须先于「混凝土」：它按型号/厚度计价，没有强度等级
        # 层状结构（路面/基层/垫层/面层/路床）才要求厚度；透层/粘层/封层按材料型号与用量，不按厚度
        "专业": "道路结构层",
        "match": re.compile(r"(路面|基层|垫层|面层|路床|水稳|碎石)"),
        "fields": [
            _f("厚度", r"(厚\s*\d+|\d+\s*(cm|mm)|层厚|深\s*\d+)", "厚度是道路结构层计价的第一要素"),
            _f("材料类型", r"(沥青|水泥|碎石|水稳|混凝土|级配|SBS|改性|浆液)", "材料类型决定定额子目"),
            _f("压实度/强度", r"(压实度|K\s*\d|≥\s*\d+\s*%|水泥含量|\d+\s*%|MPa)", "无压实度/强度要求无法判定配合比", required=False),
        ],
    },
    {
        "专业": "透层/粘层/封层",
        "match": re.compile(r"(透层|粘层|封层)"),
        "fields": [
            _f("材料/型号", r"(PC-?\d|乳化沥青|改性沥青|SBS|沥青|规格)", "型号决定主材价"),
            _f("用量", r"(用量|\d+(\.\d+)?\s*(kg/m|L/m|kg/㎡|L/㎡))", "用量决定含量", required=False),
        ],
    },
    {
        "专业": "土工合成材料",
        "match": re.compile(r"(土工|加筋|抗裂贴|格栅|注浆|锚杆)"),
        "fields": [
            _f("材料/规格", r"(抗裂贴|格栅|土工布|钢塑|镀锌|浆液|水泥浆|规格|\d+\s*(kN|g/m|mm))", "材料与规格决定主材价"),
            _f("深度/参数", r"(深\s*\d+|\d+\s*m|压力|MPa|注浆量)", "注浆/加筋的深度与参数决定含量", required=False),
        ],
    },
    {
        "专业": "混凝土",
        "match": re.compile(r"(?<!沥青)(混凝土|砼)"),
        "fields": [
            _f("强度等级", r"(C\d{2}|MU\d+|强度等级|标号)", "强度等级决定配合比与材料费"),
            _f("构件部位", r"(垫层|基础|路面|基层|面层|梁|板|柱|墙|护脚|压顶|靠背|井)", "部位决定模板与浇筑方式"),
            # 拌制方式在 13 本真实审核书中几乎一律未写（定额默认商砼），列为非必查，避免整本刷屏
            _f("拌制方式", r"(商品砼|商品混凝土|现场搅拌|泵送|非泵送)", "商砼与现场搅拌价差可达数十元/m³", required=False),
            _f("抗渗/抗冻", r"(抗渗|P\d|F\d{2}|抗冻)", "有设计要求时须写明，否则无法计价", required=False),
        ],
    },
    {
        "专业": "土方",
        "match": re.compile(r"(挖|回填|运土|土方|弃土|余方|清表)"),
        "fields": [
            _f("土/石类别", r"(一|二|三|四)类土|土类别|土壤类别|土质|石类别|岩石|软石|次坚石|坚石", "土石类别决定定额子目与机械配置"),
            _f("运距", r"(运距|运输距离|\d+\s*(km|公里))", "运距直接决定运输子目与单价"),
            _f("弃土/回填去向", r"(弃土|回填|外运|场内|不装车|堆放)", "弃土与回填是不同子目，不写无法定价"),
        ],
    },
]

_UNCLASSIFIED = "未归类"


def classify(name, feature=""):
    """归类：**先按名称判**，名称判不出才用「名称+特征前 60 字」兜底。

    名称是清单项的类型权威；直接拿「名称+特征」一起匹配会串类——实测
    「拆除路面」的特征里写着「弃土点推土机推石蹅」，会先命中土方规则；
    「现浇构件钢筋」的特征里写着「砼板块」，会先命中混凝土规则。
    """
    n = str(name or "")
    for rule in SPECIALTY_RULES:
        if rule["match"].search(n):
            return rule["专业"]
    hay = n + " " + str(feature or "")[:60]
    for rule in SPECIALTY_RULES:
        if rule["match"].search(hay):
            return rule["专业"]
    return _UNCLASSIFIED


def check_item(item):
    """检查单条清单项，返回 {专业, 缺失:[...], 可选缺:[...]}；未归类返回 None。"""
    name = str(item.get("name") or "")
    feature = str(item.get("feature") or "")
    spec = classify(name, feature)
    if spec == _UNCLASSIFIED:
        return None
    rule = next(r for r in SPECIALTY_RULES if r["专业"] == spec)
    hay = name + " " + feature
    miss, opt = [], []
    for f in rule["fields"]:
        if f["rx"].search(hay):
            continue
        rec = {"字段": f["字段"], "影响": f["影响"]}
        (miss if f["required"] else opt).append(rec)
    return {"专业": spec, "缺失": miss, "可选缺": opt}


def check_rows(rows):
    """批量检查。返回 {项数, 归类数, 未归类数, 缺失项, 按字段汇总, flags}。"""
    items, unclassified = [], 0
    by_field = {}
    for x in rows:
        r = check_item(x)
        if r is None:
            unclassified += 1
            continue
        if not r["缺失"]:
            continue
        rec = {"code": x.get("code"), "name": x.get("name"), "专业": r["专业"], "源": x.get("源"),
               "缺失": [f["字段"] for f in r["缺失"]],
               "影响": [f["影响"] for f in r["缺失"]],
               "特征": str(x.get("feature") or "").replace("\n", " / ")[:100]}
        items.append(rec)
        for f in r["缺失"]:
            by_field.setdefault(f["字段"], {"次数": 0, "示例": []})
            by_field[f["字段"]]["次数"] += 1
            if len(by_field[f["字段"]]["示例"]) < 3:
                by_field[f["字段"]]["示例"].append(
                    {"code": rec["code"], "源": rec["源"]})

    flags = []
    for field, v in sorted(by_field.items(), key=lambda kv: -kv[1]["次数"]):
        src = "；".join("%s@%s" % (s["code"], s["源"]) if isinstance(s, dict) else str(s)
                       for s in v["示例"][:2])
        flags.append("特征缺「%s」%d 项（示例 %s）" % (field, v["次数"], src))
    return {"项数": len(rows), "归类数": len(rows) - unclassified, "未归类数": unclassified,
            "缺失项数": len(items), "明细": items[:20],
            "按字段汇总": {k: {"次数": v["次数"], "示例": v["示例"]} for k, v in by_field.items()},
            "flags": flags}
