"""Local editable templates and the fixed base negative prompt."""
import settings
import json
import os
import re
import time

CONFIG_DIR = str(settings.CONFIG)
TEMPLATES_PATH = os.path.join(CONFIG_DIR, "templates.json")
NEG_RULES_PATH = os.path.join(CONFIG_DIR, "negative_rules.json")

BASE_NEGATIVE = (
    "gore, blood, wound, horror, grotesque, creepy, disgusting, mutilation, "
    "body horror, monster, zombie, decay, rotten"
)

DEFAULT_TEMPLATES = {
    "characters": [
        {"id": "character", "name": "人物占位（请填写）", "prompt": "[character and outfit]"},
        {"id": "botanist", "name": "示例 · 植物学家",
         "prompt": "adult botanist, short dark brown hair, round glasses, olive green cardigan, cream shirt"},
    ],
    "scenes": [
        {"id": "scene", "name": "场景占位（请填写）", "prompt": "[setting and light]"},
        {"id": "conservatory", "name": "示例 · 温室",
         "prompt": "a glass conservatory with potted ferns, pale wood tables, diffuse morning light"},
    ],
}

DEFAULT_NEGATIVE_RULES = {
    "base": BASE_NEGATIVE,
    "pose_additions": {
        "lying": "extra legs, twisted legs, tangled legs, floating limbs, fused legs",
        "side_lying": "confused foreground and background legs, swapped legs, disconnected feet",
        "raised_leg": "extra feet, three legs, bent backwards knee, broken ankle",
        "propped": "extra hands, four hands, fused fingers, hand melting into face, distorted elbow",
        "looking_back": "twisted neck, backwards head, broken neck, wrong facing direction",
        "back_view": "face on back of head, backwards torso, twisted spine",
        "sitting": "floating body, extra knees, merged thighs",
        "kneeling": "extra legs, fused calves, twisted ankles",
        "crouching": "broken knees, extra legs, collapsed anatomy",
        "standing": "extra legs, uneven legs, floating feet",
        "two_people": "merged bodies, fused limbs, swapped hands, extra arms, extra hands, tangled arms",
        "arms_raised": "extra arms, extra hands, four hands, distorted shoulders",
    },
    "family_additions": {
        "anima": "",
        "sdxl": "",
        "wan": "morphing, flickering face, strobing eyes, extra hands, extra fingers, tangled fingers, jump cut, camera shake",
    },
}

ACTION_WORDS_RE = re.compile(
    r"\b(standing|sitting|lying|kneeling|crouching|squatting|leaning|looking back|"
    r"over shoulder|raising|lifted|propped|running|jumping|walking|hugging|reaching|"
    r"waving|pointing|holding|bending|turning)\b",
    re.I,
)


def _atomic_write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def ensure_configs():
    os.makedirs(CONFIG_DIR, exist_ok=True)
    if not os.path.exists(TEMPLATES_PATH):
        _atomic_write_json(TEMPLATES_PATH, DEFAULT_TEMPLATES)
    if not os.path.exists(NEG_RULES_PATH):
        _atomic_write_json(NEG_RULES_PATH, DEFAULT_NEGATIVE_RULES)


def load_templates():
    ensure_configs()
    with open(TEMPLATES_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    data.setdefault("characters", [])
    data.setdefault("scenes", [])
    return data


def upsert_template(kind, item):
    if kind not in ("characters", "scenes"):
        raise ValueError(f"invalid template kind: {kind}")
    name = (item.get("name") or "").strip()
    prompt = (item.get("prompt") or "").strip()
    if not name:
        raise ValueError("template name is required")
    tid = (item.get("id") or "").strip()
    if not tid:
        prefix = "char_" if kind == "characters" else "scene_"
        tid = prefix + str(int(time.time() * 1000))
    data = load_templates()
    lst = data[kind]
    entry = {"id": tid, "name": name, "prompt": prompt}
    for i, existing in enumerate(lst):
        if existing.get("id") == tid:
            lst[i] = entry
            break
    else:
        lst.append(entry)
    _atomic_write_json(TEMPLATES_PATH, data)
    return entry, data


def delete_template(kind, tid):
    if kind not in ("characters", "scenes"):
        raise ValueError(f"invalid template kind: {kind}")
    data = load_templates()
    before = len(data[kind])
    data[kind] = [x for x in data[kind] if x.get("id") != tid]
    if len(data[kind]) == before:
        raise KeyError(f"template not found: {tid}")
    _atomic_write_json(TEMPLATES_PATH, data)
    return data


def load_negative_rules():
    ensure_configs()
    with open(NEG_RULES_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    data.setdefault("base", BASE_NEGATIVE)
    data.setdefault("pose_additions", {})
    data.setdefault("family_additions", {})
    return data


def _split_tags(s):
    return [t.strip() for t in (s or "").split(",") if t.strip()]


def build_negative(pose_tags=None, family="anima"):
    """Build full negative prompt from configurable base + family + pose anti-error rules."""
    rules = load_negative_rules()
    fam = (family or "anima").lower()
    base_tags = _split_tags(rules.get("base", BASE_NEGATIVE))
    fam_tags = _split_tags(rules.get("family_additions", {}).get(fam, ""))
    pose_map = rules.get("pose_additions", {})

    matched = []
    pose_extra_tags = []
    seen_pose = set(t.lower() for t in base_tags)
    for tag in (pose_tags or []):
        raw = pose_map.get(tag)
        if raw:
            matched.append(tag)
            for item in _split_tags(raw):
                if item.lower() not in seen_pose:
                    seen_pose.add(item.lower())
                    pose_extra_tags.append(item)

    full_tags = []
    seen = set()
    for group in (base_tags, fam_tags, pose_extra_tags):
        for item in group:
            k = item.lower()
            if k not in seen:
                seen.add(k)
                full_tags.append(item)

    return {
        "full": ", ".join(full_tags),
        "base": ", ".join(base_tags),
        "family_extra": ", ".join(fam_tags),
        "pose_extra": ", ".join(pose_extra_tags),
        "matched_tags": matched,
    }


def check_appearance_actions(text):
    """Warn if the locked appearance box accidentally contains action/pose verbs."""
    found = sorted(set(m.group(0).lower() for m in ACTION_WORDS_RE.finditer(text or "")))
    return found
