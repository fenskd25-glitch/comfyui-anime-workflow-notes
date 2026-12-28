"""WD14 still-image suggestions. Only explicitly supported prop tags leave this module."""
import csv
import settings
from time import perf_counter

import cv2
import numpy as np
import onnxruntime as ort

MODEL = settings.SHARED / "wd-swinv2-tagger-v3"
THRESHOLD = .35
EVIDENCE = ("writing", "holding_pen", "holding_pencil", "pen", "pencil", "paper",
            "desk", "table", "chair", "sitting", "looking_down", "from_side", "profile")


def prepare(image, size):
    h, w = image.shape[:2]
    n = max(h, w)
    x, y = (n - w) // 2, (n - h) // 2
    square = cv2.copyMakeBorder(image, y, n-h-y, x, n-w-x, cv2.BORDER_CONSTANT,
                                value=(255, 255, 255))
    result = cv2.resize(square, (size, size), interpolation=cv2.INTER_AREA if n > size else cv2.INTER_CUBIC)
    return result[None].astype(np.float32)


def score_image(image):
    """Use the local CPU session for this request only."""
    cv2.ocl.setUseOpenCL(False)
    with (MODEL / "selected_tags.csv").open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    options = ort.SessionOptions()
    options.intra_op_num_threads = 4
    t0 = perf_counter()
    session = ort.InferenceSession(str(MODEL / "model.onnx"), sess_options=options,
                                   providers=["CPUExecutionProvider"])
    if session.get_providers() != ["CPUExecutionProvider"]:
        raise RuntimeError("WD14 requires CPUExecutionProvider")
    t1 = perf_counter()
    in_node = session.get_inputs()[0]
    batch = prepare(image, in_node.shape[1])
    pred = session.run(None, {in_node.name: batch})[0][0]
    t2 = perf_counter()
    if len(rows) != len(pred):
        raise ValueError("WD14 label count mismatch")
    scores = {row["name"]: float(p) for row, p in zip(rows, pred) if row["category"] == "0"}
    return scores, {
        "providers": session.get_providers(), "opencv_opencl": cv2.ocl.useOpenCL(),
        "ort": ort.__version__, "input": list(batch.shape), "tag_count": len(rows),
        "load_seconds": round(t1-t0, 3), "preprocess_and_infer_seconds": round(t2-t1, 3),
    }


def suggest(scores, action):
    """Items alone do not imply holding or writing. Never assign a hand or infer gaze."""
    hits = {tag: round(scores[tag], 6) for tag in EVIDENCE if scores.get(tag, 0) > THRESHOLD}
    phrases = []
    held = max(("holding_pen", "holding_pencil"), key=lambda k: scores.get(k, 0))
    if held in hits:
        phrases.append("holding a " + held.removeprefix("holding_"))
    if "writing" in hits:
        if phrases:
            phrases[0] += " and writing"
        else:
            phrases.append("writing")
    surface = "desk" if "desk" in hits else "table" if "table" in hits else None
    if surface:
        if "writing" in hits:
            phrases[0] += " at a " + surface
        else:
            phrases.append(surface)
    if "chair" in hits and "chair" not in action:
        phrases.append("chair")
    if held not in hits:
        tool = max(("pen", "pencil"), key=lambda k: scores.get(k, 0))
        if tool in hits:
            phrases.append(tool)
    if "paper" in hits:
        phrases.append("paper")
    return {"suggestion": ", ".join(phrases), "scores": hits}


def add_suggestion(result, image):
    # Image-wide tags cannot assign actions to individuals in a group.
    if result.get("status") != "ok" or not result.get("prompt") or len(result["persons"]) != 1:
        return
    try:
        scores, info = score_image(image)
        result["wd14"] = {**suggest(scores, result["prompt"]), **info}
    except Exception as exc:
        result["warnings"].append(f"WD14 补词不可用（{type(exc).__name__}），已保留骨架结果。")
