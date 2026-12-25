"""Read the local WD14 general tags, then check the sleeve evidence on each arm."""
import csv
from pathlib import Path

import numpy as np
import folder_paths
from PIL import Image

from .design import LONG, SHORT, BARE, THREE_Q, ELBOW

WD = Path(folder_paths.models_dir) / "wd-swinv2-tagger-v3"
GARMENTS = {
    "cardigan": "针织开衫", "sweater": "毛衣", "shirt": "衬衫", "hoodie": "连帽衫",
    "jacket": "夹克", "blazer": "西装外套", "dress": "连衣裙", "skirt": "裙子",
    "shorts": "短裤", "pants": "长裤", "school_uniform": "制服", "neck_ribbon": "领结",
    "t-shirt": "T 恤", "socks": "袜子", "pantyhose": "连裤袜", "boots": "靴子",
}
NAMED = {"white":"白", "black":"黑", "red":"红", "blue":"蓝", "purple":"紫", "pink":"粉",
         "green":"绿", "brown":"棕", "yellow":"黄", "grey":"灰", "gray":"灰", "orange":"橙"}


def tag_photo(rgb):
    if not (WD / "model.onnx").is_file() or not (WD / "selected_tags.csv").is_file():
        raise FileNotFoundError("请安装 WD14 的 model.onnx 和 selected_tags.csv，再运行原衣识别。")
    import onnxruntime as ort
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 4
    opts.inter_op_num_threads = 1
    opts.log_severity_level = 3
    model = ort.InferenceSession(str(WD / "model.onnx"), sess_options=opts, providers=["CPUExecutionProvider"])
    spec = model.get_inputs()[0]
    size = spec.shape[1]
    h, w = rgb.shape[:2]
    side = max(h, w)
    square = Image.new("RGB", (side, side), "white")
    square.paste(Image.fromarray(np.rint(rgb * 255).astype(np.uint8)), ((side-w)//2, (side-h)//2))
    small = square.resize((size, size), Image.Resampling.BOX if side >= size else Image.Resampling.BICUBIC)
    bgr = np.asarray(small, dtype=np.float32)[None, :, :, ::-1].copy()
    predictions = model.run(None, {spec.name: bgr})[0][0]
    with (WD / "selected_tags.csv").open(encoding="utf-8-sig", newline="") as f:
        return {row["name"]: float(p) for row,p in zip(csv.DictReader(f), predictions) if row["category"] == "0"}


def garment_names(tags):
    if not tags:
        return "本机 WD14 不可用，仅使用手臂位置"
    found = []
    for key in sorted(GARMENTS, key=lambda k: -tags.get(k, 0)):
        if tags.get(key, 0) < .45:
            continue
        if key == "jacket" and "cardigan" in tags and tags["cardigan"] > tags[key]:
            continue
        col = max(NAMED, key=lambda v: tags.get(v + "_" + key, 0))
        prefix = NAMED[col] + "色" if tags.get(col + "_" + key, 0) > .45 else ""
        found.append(prefix + GARMENTS[key])
    return "、".join(found[:5]) or "款式不明"


def chip(rgb, point, radius):
    x, y = np.rint(point).astype(int)
    h,w = rgb.shape[:2]
    if x < 0 or x >= w or y < 0 or y >= h:
        return None
    patch = rgb[max(0,y-radius):y+radius+1, max(0,x-radius):x+radius+1]
    return np.median(patch.reshape(-1,3),axis=0)


def arm_evidence(rgb, arm, cuff, tags):
    a, b, c = arm
    span = np.linalg.norm(c[:2]-b[:2])
    if min(b[2],c[2]) < .45 or span < 18:
        return None, "遮挡或手腕位置不明", None
    k = max(2,round(span*.035))
    hand = chip(rgb, c[:2]+.18*(c[:2]-b[:2]), k)
    lower = chip(rgb, b[:2]+.55*(c[:2]-b[:2]), k)
    upper = chip(rgb, (a[:2]+b[:2])*.5, k) if a[2] >= .45 else None
    guess = {LONG:tags.get("long_sleeves",0), SHORT:tags.get("short_sleeves",0),
             BARE:tags.get("sleeveless",0), THREE_Q:tags.get("3/4_sleeves",0),
             ELBOW:tags.get("sleeves_rolled_up",0)}
    kind = max(guess, key=guess.get)
    if cuff is not None and (guess[LONG] > .26 or (hand is not None and lower is not None and np.linalg.norm(hand-lower) > .2)):
        length, note = LONG, "长袖到腕，检测到袖口"
    elif guess[kind] > .4 and hand is not None and lower is not None:
        # Compare chromaticity along the forearm. A desk lamp changes brightness.
        samples = [chip(rgb, (1.-t)*b[:2]+t*c[:2], k) for t in (.48, .63, .78, .88)]
        def hand_like(pixel):
            if pixel is None:
                return False
            color = pixel / max(.08, pixel.max())
            return np.linalg.norm(color - hand/max(.08,hand.max())) < .145
        similar = sum(hand_like(v) for v in samples) >= 2
        if kind == LONG and not similar:
            length, note = LONG, "可能是长袖，袖口未看清"
        elif kind in (SHORT, BARE, ELBOW) and similar:
            length, note = kind, "前臂与手部颜色相近，倾向" + kind
        elif kind == THREE_Q:
            length, note = kind, "可能是七分袖"
        else:
            length, note = None, "证据不一致，袖长待确认"
    else:
        length, note = None, "袖长待确认"
    cloth = lower if length in (LONG, THREE_Q) else upper if length in (ELBOW, SHORT) else None
    if cloth is not None:
        note += "  #" + "".join(f"{round(v*255):02X}" for v in cloth)
    return length, note, hand
