"""Convert one local Ollama response to the same three action formats as images."""
import json
import re
import urllib.request

import config_store
from core import CLOTHING_SLOT

OLLAMA = "http://localhost:11434"
MODEL = "qwen3:8b"
LOCAL = urllib.request.build_opener(urllib.request.ProxyHandler({}))
FAMILIES = ("anima", "wan", "sdxl")

SYSTEM = """Extract only explicitly described body actions from Chinese or English text.
Return JSON with two keys. All phrases must be plain English, without weights or punctuation.
main: ONE pose phrase starting with an -ing verb, to follow "the character is".
Include the exact orientation stated by the user (侧躺 = lying on one side, 仰躺 = lying on the back,
趴卧 = lying face down). Do not omit directions. Leave out the surface, furniture and surroundings.
details: short separate phrases for each additional limb position, to follow "with".
Do not repeat the main pose. Preserve specified sides and relations only. Never invent a side,
joint angle, gaze or gesture. Exclude appearance, age, gender, clothes, objects and setting.
If no action is described return {"main":"","details":[]}.
Example: 站着，双臂交叉 -> {"main":"standing","details":["both arms crossed"]}"""

APPEARANCE = re.compile(
    r"\b(hair|ponytail|twintail|braid|blonde|eyes?|skin|breasts?|busty|slim|tall|muscular|"
    r"girls?|boys?|woman|man|female|male|young|wearing|dress|skirt|shirt|uniform|hoodie|"
    r"jacket|socks?|stockings?|shoes?|bikini|background|room|bed|sofa|forest|city)\b", re.I)


def ollama_up(timeout=1):
    try:
        with LOCAL.open(OLLAMA + "/api/tags", timeout=timeout) as r:
            names = [m["name"] for m in json.load(r)["models"]]
        return MODEL in names, names
    except (OSError, ValueError, KeyError):
        return False, None


def _pose_tags(phrases):
    """Use the visible action phrases, not a second model guess, for the image rules."""
    patterns = {
        "lying": r"lying|reclining",
        "side_lying": r"lying on (?:\w+ )*side|lying sideways|side[- ]lying",
        "raised_leg": r"leg[s]? (?:lifted|raised)|(?:lifting|raising|raised|lifted) (?:\w+ )*legs?",
        "propped": r"(?:propp\w+|support\w+) (?:\w+ )*head|head (?:propped|supported|resting)",
        "looking_back": r"looking back|looking over (?:\w+ )*shoulder",
        "back_view": r"facing away|back to (?:the )?viewer|looking back",
        "sitting": r"sitting|seated", "standing": r"standing", "kneeling": r"kneeling",
        "crouching": r"crouching|squatting", "two_people": r"two people",
        "arms_raised": r"(?:arms?|hands?) (?:raised|lifted|overhead)|(?:raising|lifting) (?:\w+ )*(?:arms?|hands?)",
    }
    line = ", ".join(phrases)
    return [tag for tag, pat in patterns.items() if re.search(r"\b(?:" + pat + r")\b", line, re.I)]


def _result(family, prompt=None, wan=None, tags=(), reason=None):
    actions = {"anima": prompt, "sdxl": prompt, "wan": wan}
    negatives = {f: config_store.build_negative(tags, family=f) for f in FAMILIES}
    neg = negatives[family]
    return {"status": "failed" if reason else "ok", "family": family, "model": MODEL,
            "prompt": prompt, "action_prompts": actions, "action_prompt": actions[family],
            "pose_tags": list(tags), "negatives": negatives, "negative": neg["full"],
            "negative_base": neg["base"], "negative_pose_extra": neg["pose_extra"],
            "negative_family_extra": neg["family_extra"], "negative_matched_tags": neg["matched_tags"],
            "warnings": [], "failed": [{"person": 0, "reason": reason}] if reason else []}


def text_to_prompt(text, weight=1.3, timeout=180, family="anima"):
    if family not in FAMILIES:
        family = "anima"
    if not text.strip():
        return _result(family, reason="请先输入姿势描述。")
    up, info = ollama_up()
    if not up:
        reason = ("本机 Ollama 未启动或连接不上，请打开 Ollama 后重试。"
                  if info is None else f"已连接 Ollama，但未找到 {MODEL}，请检查本机模型目录。")
        return _result(family, reason=reason)

    schema = {"type": "object", "required": ["main", "details"], "properties": {
        "main": {"type": "string"},
        "details": {"type": "array", "items": {"type": "string"}},
    }}
    body = {"model": MODEL, "stream": False, "think": False, "format": schema,
            "options": {"temperature": 0, "num_predict": 300, "num_gpu": 0},
            "messages": [{"role": "system", "content": SYSTEM},
                         {"role": "user", "content": text}]}
    req = urllib.request.Request(OLLAMA + "/api/chat", data=json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    try:
        with LOCAL.open(req, timeout=timeout) as r:
            data = json.loads(json.load(r)["message"]["content"])
        main = data["main"].strip()
        details = list(dict.fromkeys(d.strip() for d in data["details"] if d.strip() and d.strip() != main))
        tags = _pose_tags([main, *details])
    except TimeoutError:
        return _result(family, reason="本地模型响应超时，请检查 Ollama 后重试。")
    except OSError:
        return _result(family, reason=f"本地模型调用失败，请检查 Ollama 和 {MODEL} 是否可用。")
    except (ValueError, KeyError, TypeError, AttributeError):
        return _result(family, reason="本地模型未返回有效姿势，请换个描述重试。")

    if not main or any(APPEARANCE.search(p) or not re.fullmatch(r"[a-zA-Z][a-zA-Z '\-]*", p)
                       for p in [main, *details]):
        return _result(family, reason="未提取到纯动作信息，请只描述姿势和肢体位置。")
    prompt = ", ".join([f"({main}:{float(weight)})", *details, CLOTHING_SLOT])
    # Both outputs describe the same pose. Keep complete phrases in the short Wan sentence.
    pose = main
    for detail in details:
        if len(pose.split()) + 1 + len(detail.split()) > 25:
            break
        pose += (" with " if pose == main else " and ") + detail
    wan = (f"The character is {pose}, holding the pose naturally with subtle breathing "
           "and a steady rhythm throughout the shot, while the camera stays locked in place "
           "with consistent framing and smooth, continuous 2D anime motion from start to finish.")
    return _result(family, prompt, wan, tags)
