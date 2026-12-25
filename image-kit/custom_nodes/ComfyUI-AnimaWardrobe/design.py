"""One garment vocabulary and the same positive-prompt rules for both Anima workflows."""
import re

DEFAULT, SCAN, KEEP, TINT, DESIGN = "沿用原提示词", "只识别原衣 · 不生图", "保留原衣换人", "保留款式改色", "指定穿搭"
SKIP, SAME, MATCH = "不指定", "同左臂", "随上衣"
LONG, THREE_Q, ELBOW, SHORT, BARE = "长袖到手腕", "七分袖到前臂", "中袖到肘", "短袖到上臂", "无袖"
LENGTH = {SKIP: None, LONG: 2., THREE_Q: 1.55, ELBOW: 1., SHORT: .46, BARE: 0.}
SLEEVES = {
    LONG: "long sleeves reaching the wrists, hands visible",
    THREE_Q: "three-quarter sleeves ending at mid-forearm, wrists visible",
    ELBOW: "elbow-length sleeves, forearms visible",
    SHORT: "short sleeves ending above the elbows, bare forearms",
    BARE: "sleeveless top, bare arms",
}
TOPS = {
    SKIP: "", "针织开衫": "cable-knit button cardigan", "套头毛衣": "knit pullover sweater",
    "衬衫": "button-up shirt", "荷叶边衬衫": "ruffled blouse", "T 恤": "T-shirt", "卫衣": "sweatshirt",
    "连帽衫": "hoodie", "运动外套": "track jacket", "夹克": "zip-up jacket", "西装外套": "tailored blazer",
    "风衣": "trench coat", "连衣裙": "one-piece dress", "背心": "vest", "旗袍": "qipao",
}
CUT = {SKIP: "", "常规": "regular fit sleeves", "罗纹收口": "ribbed cuffs",
       "泡泡袖": "puffed sleeves", "喇叭袖": "bell sleeves", "宽松袖": "loose sleeves",
       "卷起袖口": "rolled-up cuffs", "衬衫扣袖口": "buttoned cuffs", "荷叶袖": "ruffled sleeves"}
COLLARS = {SKIP: "", "圆领": "crew neck", "翻领": "folded shirt collar", "高领": "turtleneck",
           "立领": "stand collar", "V 领": "V-neck", "方领": "square neckline",
           "荷叶边领": "ruffled collar", "水手领": "sailor collar", "蝴蝶结领": "ribbon bow at collar"}
INNER = {SKIP: "", "衬衫": "button-up shirt", "T 恤": "crew-neck T-shirt", "高领针织": "turtleneck",
         "荷叶边衬衫": "frilled blouse", "连衣裙": "dress", "背心": "knit vest"}
BOTTOMS = {SKIP: "", "长裤": "trousers", "牛仔裤": "jeans", "阔腿裤": "wide-leg trousers",
           "短裤": "shorts", "百褶裙": "pleated skirt", "长裙": "maxi skirt", "及膝裙": "knee-length skirt",
           "短裙": "short skirt", "背带裤": "overalls"}
LEGS = {SKIP: "", "短袜": "ankle socks", "中筒袜": "crew socks", "及膝袜": "knee socks",
        "过膝袜": "thigh-high socks", "连裤袜": "tights", "打底裤": "leggings"}
SHOES = {SKIP: "", "运动鞋": "sneakers", "皮鞋": "leather shoes", "乐福鞋": "loafers",
         "玛丽珍鞋": "Mary Jane shoes", "短靴": "ankle boots", "长靴": "knee-high boots"}
COLORS = {
    SKIP: ("", None), "白": ("white", "edeef2"), "米白": ("ivory", "ebe1cd"),
    "浅灰": ("light gray", "b4b9c2"), "深灰": ("charcoal gray", "4f5361"), "黑": ("black", "272836"),
    "藏蓝": ("navy blue", "263e70"), "蓝": ("blue", "3569b4"), "天蓝": ("sky blue", "92c8ec"),
    "青绿": ("teal", "248783"), "墨绿": ("forest green", "245740"), "薄荷绿": ("mint green", "94d6bc"),
    "浅紫": ("lavender", "b699d6"), "紫": ("purple", "75459e"), "藕粉": ("dusty rose", "bf829a"),
    "粉": ("pink", "ec9fbc"), "红": ("red", "c53443"), "酒红": ("burgundy", "872c43"),
    "橙": ("orange", "e3803d"), "黄": ("yellow", "e8bd47"), "棕": ("brown", "84523e"),
    "卡其": ("khaki", "c6ad83"),
}
FIELDS = [
    ("top", "上身 / 外层", TOPS), ("color", "上身颜色", COLORS),
    ("left", "人物左臂", LENGTH), ("right", "人物右臂", [SAME, *LENGTH]),
    ("cut", "袖型 / 袖口", CUT), ("sleeve_color", "袖子颜色", [MATCH, *COLORS]),
    ("collar", "领型", COLLARS), ("inner", "内搭", INNER), ("inner_color", "内搭颜色", COLORS),
    ("bottom", "下装", BOTTOMS), ("bottom_color", "下装颜色", COLORS),
    ("legs", "袜子 / 腿部", LEGS), ("leg_color", "袜子颜色", COLORS),
    ("shoes", "鞋靴", SHOES), ("shoe_color", "鞋靴颜色", COLORS),
]
DEFAULTS = {name: next(iter(options)) for name, _, options in FIELDS}
DEFAULTS["detail"] = ""


def lengths(options):
    left = options["left"]
    return left, left if options["right"] == SAME else options["right"]


def sleeve_color(options):
    return options["color"] if options["sleeve_color"] == MATCH else options["sleeve_color"]


def rgb(name):
    value = COLORS[name][1]
    return tuple(v / 255. for v in bytes.fromhex(value)) if value else None


def garment(style, color):
    return " ".join(p for p in (COLORS[color][0], style) if p)


def describe(o):
    top = TOPS[o["top"]]
    if not top and o["color"] != SKIP:
        top = "top"
    parts = [garment(top, o["color"]), COLLARS[o["collar"]]]
    left, right = lengths(o)
    if left == right:
        if left != SKIP:
            parts.append(SLEEVES[left])
    else:
        parts.append("asymmetrical sleeves")
        for side, value in (("left", left), ("right", right)):
            if value == SKIP:
                continue
            if value == BARE:
                parts.append(f"bare {side} arm")
            else:
                where = {LONG: "wrist", THREE_Q: "mid-forearm", ELBOW: "elbow", SHORT: "upper arm"}[value]
                parts.append(f"the {side} sleeve ends at the {side} {where}")
    if left != BARE or right != BARE:
        parts.append(CUT[o["cut"]])
        if o["sleeve_color"] not in (MATCH, SKIP):
            parts.append(garment("sleeves", o["sleeve_color"]))
    if o["inner"] != SKIP:
        inner = garment(INNER[o["inner"]], o["inner_color"])
        parts.append("layered over " + ("an " if inner[0] in "aeiou" else "a ") + inner)
    for style, color, kinds in (("bottom","bottom_color",BOTTOMS),("legs","leg_color",LEGS),
                                ("shoes","shoe_color",SHOES)):
        if o[style] != SKIP:
            parts.append(garment(kinds[o[style]], o[color]))
    parts.append(o["detail"].strip().strip(",，"))
    return ", ".join(p for p in parts if p)


# Drop conflicting clothing tags, keeping the original editable fields untouched.
CATEGORIES = {
    "top": r"\b(?:cardigan|pullover|sweater|blouse|shirt|t[ -]?shirt|hoodie|sweatshirt|jacket|blazer|coat|vest|uniform|dress|qipao|top)\b|上衣|衬衫|连衣裙|毛衣|开衫|外套|卫衣|校服",
    "left": r"\b(?:sleeves?|sleeveless|cuffs?|bare (?:left |right )?arms?|bare forearms?)\b|袖|露臂",
    "collar": r"\b(?:collar|neckline|turtleneck|v-neck|crew neck)\b|翻领|立领|圆领|高领",
    "bottom": r"\b(?:skirt|trousers|jeans|pants|shorts|overalls)\b|半身裙|百褶裙|长裤|短裤|牛仔裤",
    "legs": r"\b(?:socks|stockings|pantyhose|tights|leggings)\b|袜|打底裤",
    "shoes": r"\b(?:shoes|sneakers|loafers|boots)\b|鞋|靴",
}


def compose(text, options):
    line = describe(options)
    if not line:
        return text, "没有指定款式，沿用原提示词。"
    selected = {key for key in CATEGORIES if options[key] != SKIP}
    if options["color"] != SKIP or options["inner"] != SKIP:
        selected.add("top")
    if options["right"] not in (SAME, SKIP) or options["cut"] != SKIP:
        selected.add("left")
    kept = []
    for tag in re.split("[,，]", text):
        tag = tag.strip()
        if not tag:
            continue
        # Long action or scene phrases may also mention clothing.
        if len(tag.split()) <= 10 and not re.search(r"\b(?:sitting|standing|looking|holding|writing|walking|wearing.*while)\b|坐在|站在|握笔", tag, re.I):
            if any(re.search(CATEGORIES[k], tag.replace("_", " "), re.I) for k in selected):
                continue
        kept.append(tag)
    return ", ".join([*kept, line]), line
