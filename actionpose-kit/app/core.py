"""CPU pose estimation and composable action prompts for Anima, SDXL and Wan."""
import math
import settings

import numpy as np
import cv2
import config_store

NEG = config_store.BASE_NEGATIVE
CLOTHING_SLOT = "[clothing details]"

VIS = 0.30            # keypoint visible threshold
Q_FAIL = 0.40         # mean confidence below this -> refuse
Q_LOW = 0.55          # below this -> "reference only"
MIN_VISIBLE_KPTS = 9  # fewer visible keypoints -> treated as cropped / unusable

_engine = None


def get_engine():
    global _engine
    if _engine is None:
        from rtmlib import Body
        if not settings.DETECTOR.is_file() or not settings.POSE_MODEL.is_file():
            raise FileNotFoundError("缺少人体检测或姿势模型，请运行安装程序检查缺项。")
        cv2.ocl.setUseOpenCL(False)
        _engine = Body(det=str(settings.DETECTOR), det_input_size=(640, 640),
                       pose=str(settings.POSE_MODEL), pose_input_size=(192, 256),
                       mode="balanced", backend="onnxruntime", device="cpu")
    return _engine


# ---------------------------------------------------------------- geometry
def _unit(v):
    n = float(np.linalg.norm(v))
    return v / n if n > 1e-6 else np.zeros_like(v)


def _angle_between(a, b):
    return math.degrees(math.acos(float(np.clip(np.dot(_unit(a), _unit(b)), -1, 1))))


def _angle_at(a, b, c):
    return _angle_between(a - b, c - b)


def _pt_seg_dist(p, a, b):
    ab = b - a
    l2 = float(np.dot(ab, ab))
    if l2 < 1e-6:
        return float(np.linalg.norm(p - a))
    t = max(0.0, min(1.0, float(np.dot(p - a, ab) / l2)))
    return float(np.linalg.norm(p - (a + t * ab)))


def _arm_anomaly(side, s, e, w, kp, vis, T):
    """Detect obviously misconnected / anatomically impossible arms (e.g. snapped onto a leg)."""
    S, E = kp[s], kp[e]
    ul = float(np.linalg.norm(E - S)) / T
    if ul > 1.8:
        return f"{side} arm length abnormal (upper arm {ul:.2f}x torso): omitted"
    if not vis[w]:
        return None
    W = kp[w]
    fl = float(np.linalg.norm(W - E)) / T
    if fl > 1.8:
        return f"{side} arm length abnormal (forearm {fl:.2f}x torso): omitted"
    # Check if forearm + wrist snapped along a visible shin (knee -> ankle)
    for lk, la in ((13, 15), (14, 16)):
        if vis[lk] and vis[la]:
            d_wa = float(np.linalg.norm(W - kp[la])) / T
            d_es = _pt_seg_dist(E, kp[lk], kp[la]) / T
            a_fs = _angle_between(W - E, kp[la] - kp[lk])
            a_fs = min(a_fs, 180.0 - a_fs)
            if d_wa < 0.20 and d_es < 0.18 and a_fs < 30.0:
                return f"{side} arm appears misconnected onto leg/ankle: omitted"
    return None


def _iou(a, b):
    x1, y1 = max(a[0], b[0]), max(a[1], b[1])
    x2, y2 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0, x2 - x1) * max(0, y2 - y1)
    ua = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / ua if ua > 0 else 0.0


def _contain(a, b):
    """fraction of box b covered by box a"""
    x1, y1 = max(a[0], b[0]), max(a[1], b[1])
    x2, y2 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0, x2 - x1) * max(0, y2 - y1)
    area_b = (b[2] - b[0]) * (b[3] - b[1])
    return inter / area_b if area_b > 0 else 0.0


CHAIR = "sitting on chair, thighs horizontal pointing forward, shins vertical, feet flat on floor"
STANDING = "standing upright, legs straight, feet planted on the ground"
SIDE = "lying on side, lower shoulder and hip resting on the surface"
SUPINE = "lying on the back, shoulders and hips resting on the surface, chest facing up"
PRONE = "lying on stomach, hips resting on the surface, chest facing down"
KNEELING = "kneeling, knees on the ground, shins resting behind"
HEELS = "kneeling, sitting back on heels, knees on the ground"
LONG_SIT = "sitting with hips supported, both legs extended forward"
CROUCH = "crouching low, hips near the heels, knees forward"
WAN_POSES = {
    CHAIR: "sitting on a chair with thighs horizontal pointing forward, shins vertical and feet flat on the floor",
    STANDING: "standing upright with legs straight and feet on the ground",
    SIDE: "lying on one side with the lower shoulder and hip resting on the surface",
    SUPINE: "lying on the back with shoulders and hips resting on the surface",
    PRONE: "lying on the stomach with hips resting on the surface",
    KNEELING: "kneeling with knees on the ground and shins resting behind",
    HEELS: "kneeling and sitting back on the heels",
    LONG_SIT: "sitting with both legs extended forward",
    CROUCH: "crouching with hips near the heels and knees forward",
}


def _face_direction(points, sc):
    """Use visible facial landmarks in a head-up frame. No gaze from confidence alone."""
    if sc[0] < .45:
        return "", False
    eyes = points[[i for i in (1, 2) if sc[i] >= .4]]
    ears = points[[i for i in (3, 4) if sc[i] >= .4]]
    if not len(eyes):
        return "", False
    nose = points[0]
    eye = eyes.mean(axis=0)
    width = abs(eyes[0, 0] - eyes[-1, 0])
    offset = abs(nose[0] - eye[0])
    drop = nose[1] - eye[1]
    ear = ears.mean(axis=0) if len(ears) else None
    span = abs(ears[0, 0] - ears[-1, 0]) if len(ears) else 0
    profile = (offset > max(.025, .55 * width) and
               ((ear is not None and abs(nose[0]-ear[0]) > max(.10, .38 * span)
                 and (nose[0]-eye[0]) * (nose[0]-ear[0]) > 0)
                or (not len(ears) and len(eyes) == 2 and width > .03)))
    bowed = False
    if ear is not None:
        # In profile the eyes foreshorten, so use the ear-to-nose slope.
        dx, dy = nose - ear
        if profile:
            bowed = drop > .035 and dy > max(.055, .32 * abs(dx))
        elif span > .12:
            bowed = dy > .32 * span and eye[1] > ear[1] + .06 * span and drop > .04
    if profile or bowed:
        return ", ".join(t for t, ok in (("side profile", profile),
                                          ("head bowed looking down", bowed)) if ok), False
    front = (len(eyes) == 2 and eyes[0, 0] > eyes[1, 0] and width > .075 and offset < .18 * width
             and .12 * width < drop < .90 * width and abs(eyes[0, 1]-eyes[1, 1]) < .28 * width
             and span > 1.35 * width and abs(nose[0] - ear[0]) < .13 * span
             and abs(nose[1] - ear[1]) < .30 * span)
    return ("looking at viewer" if front else ""), bool(front)


def _classify_pose(p, vis, legs, tilt, reclining, side_view, propped, shoulder_delta, notes):
    """Image coordinates in torso lengths, hips at the origin. Ignore occluded ankles."""
    if tilt > 135:
        return "inverted", "upside down, inverted body"
    pairs = list(legs.values())
    full = [v for v in pairs if v["knee"] is not None]
    thighs = np.array([p[v["k"]] - p[v["h"]] for v in pairs])
    shins = [p[v["a"]] - p[v["k"]] for v in full]
    if tilt >= 55 or reclining:
        stacked = shoulder_delta > .35 and vis[11] and vis[12] and abs(p[11, 1]-p[12, 1]) > .14
        if stacked or (propped and shoulder_delta > .25):
            return "lying", SIDE
        # A pair of raised heels above bent knees distinguishes prone from knees-up supine.
        if tilt >= 55 and len(full) == 2 and all(y < -.45 for x, y in shins) and all(thighs[:, 1] > -.5):
            return "lying", PRONE
        if tilt >= 55 and len(full) == 2 and all(y > .35 for x, y in shins) and all(thighs[:, 1] < -.35):
            return "lying", SUPINE
        if tilt >= 65 and side_view and vis[0] and (vis[3] or vis[4]):
            ear_y = np.mean([p[i, 1] for i in (3, 4) if vis[i]])
            dy = p[0, 1] - ear_y
            if abs(dy) > .14:
                return "lying", SUPINE if dy < 0 else PRONE
        notes.append("卧姿朝向未确定，仅保留躯干倾斜和可见腿部关系。")
        return "lying", f"lying down, torso tilted about {round(abs(90-tilt))} degrees from horizontal"

    if not legs:
        notes.append("腿部不可见，姿势未确定，仅描述躯干倾斜。")
        return "upright_nolegs", f"torso tilted about {round(tilt)} degrees from vertical"

    level = all(abs(y) <= .45 * abs(x) and abs(x) > .27 for x, y in thighs)
    together = len(pairs) == 2 and thighs[0, 0] * thighs[1, 0] > 0
    if tilt < 40 and level and (together or len(pairs) == 1) and all(62 <= v["thigh"] <= 118 for v in pairs):
        if full and all(60 <= v["knee"] <= 120 for v in full) and all(
                y > .28 and abs(x) <= .48 * y for x, y in shins):
            return "sitting", CHAIR
        # Cropped desk pose: both forearms reach forward above two parallel thighs.
        if not full and together and side_view and all(vis[7:11]):
            forward = np.sign(thighs[0, 0])
            if all((p[w, 0]-p[e, 0])*forward > .2 and abs(p[w, 1]-p[e, 1]) < .25
                   and -.8 < p[w, 1] < 0 for e, w in ((7, 9), (8, 10))):
                notes.append("脚踝被遮挡，椅坐由双腿和双前臂方向推断。小腿竖直、双脚落地为提示词建议，请核对。")
                return "sitting", CHAIR

    if tilt < 40 and full and len(full) == len(pairs):
        if all(v["knee"] < 55 and p[v["k"], 1] > 0 and
               np.linalg.norm(p[v["a"]]-p[v["h"]]) < .55 for v in full):
            return "sitting", HEELS
        if all(y > .4 for x, y in thighs) and all(abs(x) > .35 and abs(y) < .28 for x, y in shins):
            return "sitting", KNEELING
        if len(full) == 2 and all(v["knee"] > 145 for v in full):
            # Seated perspective: both legs project to the same side, wrist braced beside hip.
            supported = any(vis[w] and abs(p[w, 1]) < .24 and abs(p[w, 0]) < .75
                            and p[w, 0]*thighs[0, 0] < 0 for w in (9, 10))
            if together and (level or (supported and all(abs(x) > .27 for x, y in thighs)
                                       and all(abs(x) > .18 for x, y in shins))):
                return "sitting", LONG_SIT
            if tilt < 30 and all(y > .35 and abs(x) < .60*y for x, y in thighs) and all(
                    y > .3 and abs(x) < .60*y for x, y in shins):
                return "standing", STANDING
        if len(full) == 2 and all(v["knee"] < 105 for v in full) and all(
                p[v["a"], 1] > .35 and p[v["k"], 1] < .22 for v in full):
            return "crouching", CROUCH

    if tilt < 40 and together and all(65 < v["thigh"] < 125 for v in pairs):
        notes.append("可见坐姿，支撑方式未确定，仅保留可见腿部方向。")
        return "sitting", "sitting"
    notes.append("姿势分类不确定，仅描述躯干角度和可见腿部方向，请核对。")
    return "upright", f"torso tilted about {round(tilt)} degrees from vertical"


# ---------------------------------------------------------------- per person
def analyze_person(kp, sc, box=None):
    """Return dict(status, quality, tags, main_candidates, notes, meta)."""
    kp = np.asarray(kp, dtype=float)
    sc = np.asarray(sc, dtype=float)
    vis = sc >= VIS
    quality = float(sc.mean())
    res = {"quality": round(quality, 3), "visible_kpts": int(vis.sum()),
           "notes": [], "main": [], "parts": [], "status": "ok", "meta": {}}

    if quality < Q_FAIL:
        res["status"] = "failed"
        res["notes"].append(f"low confidence {quality:.2f} (<{Q_FAIL}): skeleton is mostly guesswork, refusing to describe")
        return res
    if res["visible_kpts"] < MIN_VISIBLE_KPTS:
        res["status"] = "failed"
        res["notes"].append(f"only {res['visible_kpts']}/17 keypoints visible: cropped or occluded body, refusing to describe")
        return res
    if quality < Q_LOW:
        res["status"] = "low"
        res["notes"].append(f"confidence {quality:.2f} is low: reference only, please verify")

    sh_ids = [i for i in (5, 6) if vis[i]]
    hp_ids = [i for i in (11, 12) if vis[i]]
    if not sh_ids or not hp_ids:
        res["status"] = "failed"
        res["notes"].append("shoulders or hips not visible: cannot determine torso, refusing to describe")
        return res
    sh = kp[sh_ids].mean(axis=0)
    hp = kp[hp_ids].mean(axis=0)
    T = float(np.linalg.norm(sh - hp))
    if T < 8:
        res["status"] = "failed"
        res["notes"].append("torso too small/degenerate in image")
        return res
    d = _unit(hp - sh)                       # torso "down" axis
    u = -d                                   # torso "up" axis
    r_img = np.array([-u[1], u[0]])          # viewer's right perpendicular to torso
    up_img = np.array([0.0, -1.0])
    tilt = _angle_between(sh - hp, up_img)   # 0 = upright, 90 = horizontal
    span = None
    sh_signed = None
    sh_ydiff = 0.0
    if vis[5] and vis[6]:
        span = float(np.linalg.norm(kp[5] - kp[6]) / T)
        sh_signed = float(np.dot(kp[5] - kp[6], r_img) / T)
        sh_ydiff = float(abs(kp[5][1] - kp[6][1]) / T)
    hp_signed = float(np.dot(kp[11] - kp[12], r_img) / T) if (vis[11] and vis[12]) else None
    ey_signed = float(np.dot(kp[1] - kp[2], r_img) / T) if (vis[1] and vis[2]) else None
    face_pts = [i for i in range(5) if vis[i]]
    head = kp[face_pts].mean(axis=0) if face_pts else None
    face_visible = bool(np.all(sc[:3] >= .5))
    # Rotate only reclining poses. An upright lean may itself be a head-bow cue.
    face_points = (kp - sh) / T
    if tilt >= 35:
        face_points = face_points @ np.column_stack((r_img, d))
    direction, face_front = _face_direction(face_points, sc)
    torso_back = bool(sh_signed is not None and sh_signed < -0.15 and (hp_signed is None or hp_signed < -0.10))
    torso_back_wide = bool(sh_signed is not None and sh_signed < -0.40 and hp_signed is not None and hp_signed < -0.20)
    eyes_inverted = bool(ey_signed is not None and ey_signed < -0.10)
    res["meta"].update({"torso_tilt_deg": round(tilt, 1),
                        "shoulder_span_ratio": None if span is None else round(span, 2),
                        "sh_signed": None if sh_signed is None else round(sh_signed, 2),
                        "hp_signed": None if hp_signed is None else round(hp_signed, 2),
                        "ey_signed": None if ey_signed is None else round(ey_signed, 2),
                        "torso_back": torso_back,
                        "face_front": face_front})

    # ---- anatomical contradiction guard (e.g. hugging couple stitched into 1 skeleton) ----
    if face_visible and eyes_inverted and (torso_back_wide or (sh_signed is not None and sh_signed > 0.40)):
        res["status"] = "failed"
        res["meta"]["anatomy_conflict"] = True
        res["notes"].append(
            "anatomical contradiction (back-facing torso with inverted high-confidence facial keypoints): "
            "likely two close-contact/hugging people merged into one skeleton, refusing to describe"
            if torso_back_wide else
            "anatomical contradiction (front torso with inverted facial keypoints): skeleton unreliable, refusing to describe"
        )
        return res

    # ---- near/far estimate (only meaningful for side views) ----
    side_view = span is not None and span < 0.45
    near_side = None
    if side_view:
        left_s = float(sc[[5, 7, 9, 11, 13, 15]].mean())
        right_s = float(sc[[6, 8, 10, 12, 14, 16]].mean())
        if abs(left_s - right_s) > 0.03:
            near_side = "left" if left_s > right_s else "right"
            res["notes"].append("near/far side estimated from keypoint confidence (2D cannot see depth): please verify")

    def depth(side):
        if near_side is None:
            return ""
        return "near " if side == near_side else "far "

    # ---- posture ----
    legs = {}
    for side, (h, k, a) in {"left": (11, 13, 15), "right": (12, 14, 16)}.items():
        if vis[h] and vis[k]:
            thigh = _angle_between(kp[k] - kp[h], d)
            knee = _angle_at(kp[h], kp[k], kp[a]) if vis[a] else None
            legs[side] = {"thigh": thigh, "knee": knee, "h": h, "k": k, "a": a}
    res["meta"]["legs"] = {s: {"thigh_to_torso_deg": round(v["thigh"], 1),
                               "knee_deg": None if v["knee"] is None else round(v["knee"], 1)}
                           for s, v in legs.items()}

    # Pre-check reclining / propped cues so semi-reclining side-lying (35-55 deg) isn't misread as kneeling/sitting
    any_leg_raised = any(
        (vis[v["a"]] and kp[v["a"]][1] < kp[v["h"]][1] - 0.15 * T) or (kp[v["k"]][1] < (sh[1] + hp[1]) / 2)
        for v in legs.values()
    )
    any_leg_stretched_side = any(
        vis[v["a"]] and abs(kp[v["a"]][0] - kp[v["h"]][0]) > 1.2 * T and abs(kp[v["a"]][1] - kp[v["h"]][1]) < 0.8 * T
        for v in legs.values()
    )
    any_hand_propping = False
    if head is not None:
        for s_i, e_i, w_i in ((5, 7, 9), (6, 8, 10)):
            if vis[s_i] and vis[e_i] and vis[w_i]:
                if float(np.linalg.norm(kp[w_i] - head)) < 0.55 * T and _angle_at(kp[s_i], kp[e_i], kp[w_i]) < 120:
                    any_hand_propping = True
    reclining = (tilt >= 35) and (any_leg_raised or any_leg_stretched_side or any_hand_propping)

    posture, posture_tag = _classify_pose(
        (kp-hp)/T, vis, legs, tilt, reclining, side_view, any_hand_propping, sh_ydiff, res["notes"])
    res["meta"]["posture"] = posture
    res["meta"]["posture_tag"] = posture_tag
    looking_back = bool(torso_back and face_visible and ey_signed is not None and ey_signed > 0)
    facing = direction
    if looking_back:
        facing = "back to viewer, looking back over shoulder"
        if direction and not face_front:
            facing += ", " + direction
    elif torso_back:
        facing = ", ".join(filter(None, ("back to viewer", direction)))
    res["meta"]["facing"] = facing
    res["meta"]["looking_back"] = looking_back
    res["parts"].append(posture_tag)
    res["parts"].append(facing)

    # ---- arms ----
    arm_infos = {}
    for side, (s, e, w) in {"left": (5, 7, 9), "right": (6, 8, 10)}.items():
        if not (vis[s] and vis[e]):
            res["notes"].append(f"{side} arm not fully visible: omitted")
            continue
        anom = _arm_anomaly(side, s, e, w, kp, vis, T)
        if anom:
            res["notes"].append(anom)
            continue
        S, E = kp[s], kp[e]
        ua = _angle_between(E - S, d)
        if ua < 30:
            upper = "upper arm hanging along the body"
        elif ua < 75:
            upper = "upper arm angled slightly away from the body"
        elif ua < 120:
            upper = "upper arm lifted out to the side"
        else:
            upper = "upper arm raised up toward the head"
        chain = [f"{side} {upper}"]
        info = {"upper_to_torso": ua, "raised_up": ua >= 120}
        hand_txt = None
        propped = False
        overhead = False
        if vis[w]:
            W = kp[w]
            ea = _angle_at(S, E, W)
            if ea > 155:
                elbow = "elbow straight"
            elif ea > 115:
                elbow = "elbow slightly bent"
            elif ea > 70:
                elbow = "elbow bent"
            else:
                elbow = "elbow sharply folded"
            fa = _angle_between(W - E, d)
            near_head = head is not None and float(np.linalg.norm(W - head)) < .55 * T
            hip_i = 11 if side == "left" else 12
            on_hip = vis[hip_i] and float(np.linalg.norm(W - kp[hip_i])) < 0.35 * T and ea < 145
            proj = float(np.dot(W - sh, d))
            overhead = proj < -0.55 * T
            if near_head and ea < 135:
                if posture == "lying" and W[1] < E[1] - .15*T:
                    hand_txt = f"{side} hand supporting the head"
                    propped = True
                else:
                    hand_txt = f"{side} hand near the head"
            elif overhead:
                hand_txt = f"{side} hand reaching above the head"
            elif on_hip:
                hand_txt = f"{side} hand on hip"
            elif posture in ("standing", "upright") and ua < 30 and ea > 150 and fa < 45:
                hand_txt = f"{side} hand hanging at side"
            if propped:
                fore = "forearm angled up supporting head"
            elif posture_tag == CHAIR and abs(W[1]-E[1]) < .25*T and any(
                    (W[0]-E[0])*np.sign(kp[v["k"], 0]-kp[v["h"], 0]) > .2*T for v in legs.values()):
                fore = "forearm reaching forward"
                info["forward"] = True
            elif fa > 135:
                fore = "forearm pointing up"
            elif fa < 45:
                fore = "forearm pointing down"
            else:
                fore = "forearm held across"
            chain.append(f"{side} {elbow}")
            chain.append(f"{side} {fore}")
            if hand_txt:
                chain.append(hand_txt)
            info.update({"elbow_deg": ea, "propped": propped, "overhead": overhead, "hand_txt": hand_txt})
        else:
            res["notes"].append(f"{side} hand not visible: forearm/hand omitted")
        arm_infos[side] = info
        label = depth(side)
        txt = ", ".join(chain)
        if label:
            txt = ", ".join(c.replace(f"{side} ", f"{label}{side} ", 1) for c in chain)
        res["parts"].append(("ARM_" + side, txt))

    # ---- legs ----
    lifted_side = None
    for side, v in legs.items():
        h, k, a = v["h"], v["k"], v["a"]
        kn = v["knee"]
        chain = []
        if posture_tag not in (CHAIR, STANDING, LONG_SIT, HEELS, KNEELING, CROUCH):
            dy = (kp[k, 1] - kp[h, 1]) / T
            where = "level with the hip" if abs(dy) < .15 else ("above the hip" if dy < 0 else "below the hip")
            chain.append(f"{side} knee {where}")
            if kn is not None:
                bend = "straight" if kn > 155 else "slightly bent" if kn > 120 else "bent" if kn > 80 else "deeply folded"
                chain.append(f"{side} knee {bend}")
        lifted = False
        if vis[a]:
            A = kp[a]
            if posture in ("lying",):
                lifted = bool(A[1] < kp[h][1] - 0.20 * T)
            elif posture == "upright":
                other = "right" if side == "left" else "left"
                oa = legs.get(other, {}).get("a")
                if oa is not None and vis[oa]:
                    lifted = bool(A[1] < kp[oa][1] - 0.40 * T)
            if lifted:
                chain.append(f"{side} foot lifted off the ground")
                lifted_side = lifted_side or side
        elif posture_tag != CHAIR:
            res["notes"].append(f"{side} ankle/foot not visible: lower leg omitted")
        v["lifted"] = lifted
        label = depth(side)
        if label:
            chain = [c.replace(f"{side} ", f"{label}{side} ", 1) for c in chain]
        if chain:
            res["parts"].append(("LEG_" + side, ", ".join(chain)))

    # ---- main-action candidates (priority order) ----
    res["meta"]["lifted_side"] = lifted_side
    cands = []
    if lifted_side:
        v = legs[lifted_side]
        cands.append((1, f"{depth(lifted_side)}{lifted_side} leg raised in the air, knee bent, foot lifted"
                      if (v["knee"] is not None and v["knee"] < 150) else
                      f"{depth(lifted_side)}{lifted_side} leg raised in the air, foot lifted"))
    for side, info in arm_infos.items():
        if info.get("propped"):
            cands.append((2, f"head propped on {side} hand, {side} elbow bent supporting head"))
            res["meta"]["propped_side"] = side
    if looking_back:
        cands.append((2, facing))
    for side, info in arm_infos.items():
        if info.get("overhead") or info.get("raised_up"):
            cands.append((3, f"{side} arm raised above the head"))
    if posture in ("lying", "inverted", "sitting", "crouching"):
        cands.append((4, posture_tag))
    cands.append((5, posture_tag))
    res["main"] = sorted(cands, key=lambda x: x[0])
    res["meta"]["arms"] = {s: {k: (round(v, 1) if isinstance(v, float) else v) for k, v in i.items()}
                           for s, i in arm_infos.items()}

    # ---- merged-people suspicion ----
    if box is not None:
        bw, bh = box[2] - box[0], box[3] - box[1]
        if posture in ("standing", "upright", "sitting") and posture_tag != CHAIR and bw / max(bh, 1) > 0.95:
            res["notes"].append("detection box unusually wide for one upright person: two people may have been merged into one skeleton")
            res["meta"]["possible_merge"] = True
    return res


# ---------------------------------------------------------------- compose
def _fmt_person(p, weight, main_text, include_main_weight=True):
    """Compose tag list for one person; returns list of tags."""
    tags = []
    posture, facing = p["parts"][0], p["parts"][1]
    if main_text == posture and include_main_weight:
        tags.append(f"({posture}:{weight})")
    else:
        tags.append(posture)
    if main_text == facing and include_main_weight:
        tags.append(f"({facing}:{weight})")
    elif facing:
        tags.append(facing)
    # Keep propped-head detail unweighted if main action is another action (e.g. raised leg)
    pside = p["meta"].get("propped_side")
    if pside and (not main_text or "head propped" not in main_text):
        tags.append(f"head propped on {pside} hand")
    arms = [x for x in p["parts"][2:] if isinstance(x, tuple)]
    for kind, txt in arms:
        if kind.startswith("ARM_") or kind.startswith("LEG_"):
            tags.append(txt)
    return tags


def compose(people, boxes, weight=1.3):
    """people: list of analyze_person results (ordered left to right in the frame)."""
    ok = [p for p in people if p["status"] in ("ok", "low")]
    out = {"status": "ok", "prompt": None, "negative": NEG, "warnings": [], "failed": []}
    for i, p in enumerate(people):
        if p["status"] == "failed":
            out["failed"].append({"person": i + 1, "reason": "; ".join(p["notes"])})
    if not ok:
        out["status"] = "failed"
        return out
    if out["failed"]:
        out["status"] = "partial"
    for i, p in enumerate(people):
        if p["status"] == "low":
            out["warnings"].append(f"person {i + 1}: " + "; ".join(p["notes"]))
        elif p["status"] == "ok" and p["notes"]:
            out["warnings"].append(f"person {i + 1}: " + "; ".join(p["notes"]))

    # one main action over the whole image
    best = None
    for idx, p in enumerate(people):
        if p["status"] == "failed" or not p["main"]:
            continue
        pr, txt = p["main"][0]
        if best is None or pr < best[0]:
            best = (pr, idx, txt)
    main_idx, main_text = (best[1], best[2]) if best else (None, None)

    blocks = []
    if len(ok) == 1:
        idx = people.index(ok[0])
        tags = _fmt_person(ok[0], weight, main_text if idx == main_idx else None)
        if main_text and main_text not in (ok[0]["parts"][0], ok[0]["parts"][1]):
            tags.insert(1, f"({main_text}:{weight})")
        blocks.append(", ".join(tags))
    else:
        # two or more: near/far by box bottom edge + size
        order = []
        for i, p in enumerate(people):
            if p["status"] == "failed":
                continue
            b = boxes[i]
            order.append((i, b[3], (b[2] - b[0]) * (b[3] - b[1])))
        near_idx = max(order, key=lambda x: (x[1], x[2]))[0]
        for i, p in enumerate(people):
            if p["status"] == "failed":
                continue
            b = boxes[i]
            cx = (b[0] + b[2]) / 2
            lr = "left of frame" if cx < (boxes[:, 0].min() + boxes[:, 2].max()) / 2 else "right of frame"
            depth = "foreground" if i == near_idx else "background"
            head = f"person {i + 1} ({lr}, {depth})"
            tags = _fmt_person(p, weight, main_text if i == main_idx else None)
            if i == main_idx and main_text and main_text not in (p["parts"][0], p["parts"][1]):
                tags.insert(1, f"({main_text}:{weight})")
            blocks.append(head + ": " + ", ".join(tags))
        out["warnings"].append("near/far between people estimated from box position/size (2D): please verify")
    out["prompt"] = " | ".join(blocks) + f", {CLOTHING_SLOT}"
    out["main_action"] = main_text
    return out


# ---------------------------------------------------------------- pose tags / family formatting
def extract_pose_tags(result):
    """Extract normalized pose rule tags from usable persons for configurable negative additions."""
    if result.get("status") == "failed":
        return []
    ok = [p for p in result.get("persons", []) if p.get("status") in ("ok", "low")]
    if not ok:
        return []
    tags = []

    def add(t):
        if t and t not in tags:
            tags.append(t)

    if len(ok) >= 2:
        add("two_people")
    for p in ok:
        m = p.get("meta") or {}
        posture = m.get("posture")
        ptag = m.get("posture_tag") or ""
        if posture == "lying":
            add("lying")
            if "on side" in ptag:
                add("side_lying")
        elif posture == "sitting":
            add("kneeling" if "kneeling" in ptag else "sitting")
        elif posture in ("crouching", "standing"):
            add(posture)
        if m.get("lifted_side"):
            add("raised_leg")
        if m.get("propped_side"):
            add("propped")
        if m.get("looking_back"):
            add("looking_back")
            add("back_view")
        elif m.get("torso_back"):
            add("back_view")
        for arm in (m.get("arms") or {}).values():
            if arm.get("overhead") or arm.get("raised_up"):
                add("arms_raised")
    return tags


def _compact_arm_phrase(side, arm):
    if arm.get("propped"):
        return f"{side} hand propping the head"
    if arm.get("overhead") or arm.get("raised_up"):
        return f"{side} arm raised up"
    ea = arm.get("elbow_deg")
    ua = arm.get("upper_to_torso", 0)
    ht = arm.get("hand_txt") or ""
    if "near the head" in ht:
        return f"{side} hand raised near the head"
    if "on hip" in ht:
        return f"{side} hand on hip"
    if arm.get("forward"):
        return f"{side} forearm reaching forward"
    if ea is not None and ea < 95:
        return f"{side} arm bent in front"
    if ea is not None and ea < 145:
        return f"{side} elbow slightly bent"
    if ua >= 60:
        return f"{side} arm lifted to the side"
    return f"{side} arm hanging straight"


def _person_summary_phrase(p):
    """Short natural-language pose summary (gender-neutral, no appearance details)."""
    m = p.get("meta") or {}
    ptag = m.get("posture_tag") or m.get("posture") or "in position"
    facing = m.get("facing") or ""
    bits = [WAN_POSES.get(ptag, ptag)]
    if "looking back over shoulder" in facing:
        bits.append("looking back over the shoulder")
    elif "back to viewer" in facing:
        bits.append("with the back to the viewer")
    if "looking at viewer" in facing:
        bits.append("looking at the viewer")
    if "profile" in facing:
        bits.append("in side profile")
    if "head bowed" in facing:
        bits.append("head bowed and looking down")

    details = []
    pside = m.get("propped_side")
    if pside:
        details.append(f"head propped on the {pside} hand")
    lside = m.get("lifted_side")
    if lside:
        kn = ((m.get("legs") or {}).get(lside) or {}).get("knee_deg")
        details.append(f"{lside} leg raised with knee bent" if (kn is not None and kn < 150) else f"{lside} leg raised")
    arms = m.get("arms") or {}
    if len(arms) == 2 and not pside:
        l_p = _compact_arm_phrase("left", arms["left"])
        r_p = _compact_arm_phrase("right", arms["right"])
        if l_p.replace("left ", "") == r_p.replace("right ", ""):
            limb, _, phrase = l_p.removeprefix("left ").partition(" ")
            details.append(f"both {limb}s {phrase}")
        else:
            details.append(f"{l_p} and {r_p}")
    else:
        for s in ("left", "right"):
            if s in arms and s != pside:
                details.append(_compact_arm_phrase(s, arms[s]))
    if details:
        bits.append("with " + ", ".join(details[:2]))
    return ", ".join(bits)


def format_family_action(result, family="anima"):
    """Format action box for target ComfyUI model family (anima / sdxl / wan)."""
    fam = (family or "anima").lower()
    if result.get("status") == "failed" or not result.get("prompt"):
        return None
    if fam in ("anima", "sdxl"):
        return result["prompt"]
    # Wan 2.2: natural-language English sentence (40-65 words, no (x:1.3) weights, action-first)
    ok = [p for p in result.get("persons", []) if p.get("status") in ("ok", "low")]
    if not ok:
        return None
    if len(ok) == 1:
        summary = _person_summary_phrase(ok[0])
        return (
            f"Locked steady camera, smooth 2D anime motion: the character is {summary}, "
            "holding the pose naturally with subtle breathing and steady framing."
        )
    parts = [f"person {i + 1} is {_person_summary_phrase(p)}" for i, p in enumerate(ok[:2])]
    return (
        f"Locked steady camera, smooth 2D anime motion: {'; '.join(parts)}, "
        "keeping clear separation, natural gentle breathing, and steady framing."
    )


def build_wan_transition(first_res, last_res):
    """Build ONE concise English Wan-ready transition sentence from first -> last skeleton."""
    if not first_res or not last_res:
        return None
    if first_res.get("status") == "failed" or last_res.get("status") == "failed":
        return None
    ok1 = [p for p in first_res.get("persons", []) if p.get("status") in ("ok", "low")]
    ok2 = [p for p in last_res.get("persons", []) if p.get("status") in ("ok", "low")]
    if not ok1 or not ok2:
        return None

    p1, p2 = ok1[0], ok2[0]
    s1, s2 = _person_summary_phrase(p1), _person_summary_phrase(p2)

    # Measure concrete limb changes strictly from skeleton angles
    m1, m2 = p1.get("meta") or {}, p2.get("meta") or {}
    a1, a2 = m1.get("arms") or {}, m2.get("arms") or {}
    changes = []
    for side in ("left", "right"):
        if side in a1 and side in a2:
            du = (a2[side].get("upper_to_torso") or 0) - (a1[side].get("upper_to_torso") or 0)
            de = (a2[side].get("elbow_deg") or 180) - (a1[side].get("elbow_deg") or 180)
            if du > 25:
                changes.append(f"lifting the {side} arm")
            elif du < -25:
                changes.append(f"lowering the {side} arm")
            elif de < -30:
                changes.append(f"bending the {side} elbow inward")
            elif de > 30:
                changes.append(f"extending the {side} arm straight")

    if s1 == s2 and not changes:
        return (
            f"Locked steady camera, smooth 2D anime motion: the character holds the pose ({s1}) "
            "steadily from start to end with subtle natural motion and stable framing."
        )
    if s1 == s2 and changes:
        return (
            f"Locked steady camera, smooth 2D anime motion: while remaining {m1.get('posture_tag') or 'in place'}, "
            f"the character smoothly moves by {' and '.join(changes[:2])}, keeping steady framing and clean limb continuity."
        )
    extra = f" while {' and '.join(changes[:2])}" if changes else ""
    return (
        f"Locked steady camera, smooth 2D anime motion: the character smoothly transitions from {s1} "
        f"to {s2}{extra}, keeping steady framing and natural limb continuity."
    )


# ---------------------------------------------------------------- image / video
def analyze_image(img_bgr, weight=1.3, expect_people=None, family="anima"):
    eng = get_engine()
    fam = (family or "anima").lower()
    bboxes = eng.det_model(img_bgr)
    result = {"image_size": [int(img_bgr.shape[1]), int(img_bgr.shape[0])], "family": fam, "persons": []}
    if expect_people:
        result["expect_people"] = int(expect_people)
    if bboxes is None or len(bboxes) == 0:
        neg_info = config_store.build_negative([], family=fam)
        result.update({
            "status": "failed", "prompt": None, "action_prompt": None,
            "negative": neg_info["full"], "negative_base": neg_info["base"],
            "negative_pose_extra": neg_info["pose_extra"],
            "negative_family_extra": neg_info["family_extra"],
            "negative_matched_tags": neg_info["matched_tags"],
            "pose_tags": [], "warnings": [],
            "failed": [{"person": 0, "reason": "no person detected"}],
        })
        return result, None, None
    kps, scs = eng.pose_model(img_bgr, bboxes=bboxes)
    bboxes = np.asarray(bboxes, dtype=float)
    # order left to right
    order = np.argsort((bboxes[:, 0] + bboxes[:, 2]) / 2)
    bboxes, kps, scs = bboxes[order], kps[order], scs[order]
    people = [analyze_person(kps[i], scs[i], bboxes[i]) for i in range(len(bboxes))]
    # detector fragments: a failed skeleton whose box sits inside a usable person's box is a
    # duplicate/partial box of the same body, not a second person -> drop it, keep a note.
    keep = []
    dropped = 0
    for i, p in enumerate(people):
        frag = False
        if p["status"] == "failed":
            for j, q in enumerate(people):
                if j != i and q["status"] in ("ok", "low") and _contain(bboxes[j], bboxes[i]) > 0.6:
                    frag = True
        if frag:
            dropped += 1
        else:
            keep.append(i)
    if dropped:
        people = [people[i] for i in keep]
        bboxes, kps, scs = bboxes[keep], kps[keep], scs[keep]
        if people:
            people[0]["notes"].append(f"ignored {dropped} fragment box(es) of the same body")
    overlap_fail = False
    live = [i for i, p in enumerate(people) if p["status"] in ("ok", "low")]
    for a in range(len(live)):
        for b in range(a + 1, len(live)):
            i, j = live[a], live[b]
            if _iou(bboxes[i], bboxes[j]) > 0.25 or _contain(bboxes[i], bboxes[j]) > 0.6 or _contain(bboxes[j], bboxes[i]) > 0.6:
                overlap_fail = True
    if overlap_fail and len(people) >= 2:
        result.update({"status": "failed", "prompt": None, "negative": NEG, "warnings": [],
                       "failed": [{"person": 0, "reason": "people overlap heavily (close contact): skeletons are not reliable, refusing to invent an action"}]})
    elif expect_people and int(expect_people) >= 2 and len(live) < int(expect_people):
        reasons = [{"person": 0, "reason": f"two-person mode enabled (expected {int(expect_people)}), but only detected {len(live)} usable skeleton(s): likely close-contact overlap merged into one, refusing to describe"}]
        for i, p in enumerate(people):
            if p["status"] == "failed":
                reasons.append({"person": i + 1, "reason": "; ".join(p["notes"])})
        result.update({"status": "failed", "prompt": None, "negative": NEG, "warnings": [], "failed": reasons})
    else:
        result.update(compose(people, bboxes, weight))
    for i, p in enumerate(people):
        result["persons"].append({"id": i + 1, "status": p["status"], "quality": p["quality"],
                                  "visible_kpts": p["visible_kpts"], "notes": p["notes"], "meta": p["meta"],
                                  "box": [round(float(x), 1) for x in bboxes[i]]})

    pose_tags = extract_pose_tags(result)
    neg_info = config_store.build_negative(pose_tags, family=fam)
    result["pose_tags"] = pose_tags
    result["negative"] = neg_info["full"]
    result["negative_base"] = neg_info["base"]
    result["negative_pose_extra"] = neg_info["pose_extra"]
    result["negative_family_extra"] = neg_info["family_extra"]
    result["negative_matched_tags"] = neg_info["matched_tags"]
    result["action_prompt"] = format_family_action(result, family=fam)
    return result, kps, scs


def draw_preview(img_bgr, kps, scs):
    from rtmlib import draw_skeleton
    out = img_bgr.copy()
    if kps is not None:
        out = draw_skeleton(out, kps, scs, openpose_skeleton=False, kpt_thr=VIS)
    return out


def extract_frames(video_path, every_sec=0.5, max_frames=16):
    cap = cv2.VideoCapture(video_path)
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    step = max(1, int(round(fps * every_sec)))
    idxs = list(range(0, total, step)) if total else []
    if len(idxs) > max_frames:
        idxs = [idxs[int(i * (len(idxs) - 1) / (max_frames - 1))] for i in range(max_frames)]
    frames = []
    for i in idxs:
        cap.set(cv2.CAP_PROP_POS_FRAMES, i)
        ok, fr = cap.read()
        if ok:
            frames.append((round(i / fps, 2), fr))
    cap.release()
    return frames, fps


def _pick_endpoint_frame(cap, candidates, fps, weight, expect_people, label):
    """Check adjacent frames in order. Never skip a closer usable frame."""
    first_try = None
    for pos, idx in enumerate(candidates):
        if int(cap.get(cv2.CAP_PROP_POS_FRAMES)) != idx:
            cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, fr = cap.read()
        if not ok:
            continue
        r, kps, scs = analyze_image(fr, weight=weight, expect_people=expect_people, family="anima")
        t = round(idx / fps, 2)
        item = {"frame_idx": int(idx), "t": t, "fallback_note": None,
                "result": r, "kps": kps, "scs": scs, "img_bgr": fr}
        if first_try is None:
            first_try = item
        if r["status"] != "failed":
            if pos:
                start = round(candidates[0] / fps, 2)
                item["fallback_note"] = f"{label} {start}s 识别失败，已向内回退至 {t}s（帧号 {idx}，从 0 计）"
            return item
    return first_try


def analyze_video_first_last(video_path, weight=1.3, expect_people=None, family="wan"):
    """Extract first & last valid frames, produce two static action boxes + one Wan transition sentence."""
    fam = (family or "wan").lower()
    cap = cv2.VideoCapture(video_path)
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    if total <= 0:
        cap.release()
        neg_info = config_store.build_negative([], family=fam)
        return {
            "fps": fps, "total_frames": 0, "status": "failed",
            "first": None, "last": None, "transition_prompt": None,
            "failed": [{"person": 0, "reason": "cannot read video frames"}],
            "pose_tags": [], "negative": neg_info["full"], "negative_base": neg_info["base"],
            "negative_pose_extra": "", "negative_family_extra": neg_info["family_extra"],
            "negative_matched_tags": [],
        }

    # Keep the endpoint windows symmetric, including short clips.
    radius = max(int(total > 2), total // 4)
    first_cands = range(radius + 1)
    last_cands = range(total - 1, total - 2 - radius, -1)

    first = _pick_endpoint_frame(cap, first_cands, fps, weight, expect_people, "首帧")
    last = _pick_endpoint_frame(cap, last_cands, fps, weight, expect_people, "尾帧")
    cap.release()

    r1 = first["result"] if first else None
    r2 = last["result"] if last else None
    ok1 = bool(r1 and r1["status"] != "failed")
    ok2 = bool(r2 and r2["status"] != "failed")
    transition = build_wan_transition(r1, r2) if (ok1 and ok2) else None

    pose_tags = []
    for r in (r1, r2):
        if r:
            for t in r.get("pose_tags", []):
                if t not in pose_tags:
                    pose_tags.append(t)
    neg_info = config_store.build_negative(pose_tags, family=fam)

    failed = []
    if not ok1:
        failed.append({"person": 0, "reason": "首帧识别失败：" + "; ".join(f["reason"] for f in (r1.get("failed", []) if r1 else [{"reason": "无法读帧"}]))})
    if not ok2:
        failed.append({"person": 0, "reason": "尾帧识别失败：" + "; ".join(f["reason"] for f in (r2.get("failed", []) if r2 else [{"reason": "无法读帧"}]))})

    status = "ok" if (ok1 and ok2) else ("partial" if (ok1 or ok2) else "failed")
    return {
        "fps": round(float(fps), 2),
        "total_frames": total,
        "duration_s": round(total / fps, 2),
        "family": fam,
        "status": status,
        "first": first,
        "last": last,
        "transition_prompt": transition,
        "failed": failed,
        "pose_tags": pose_tags,
        "negative": neg_info["full"],
        "negative_base": neg_info["base"],
        "negative_pose_extra": neg_info["pose_extra"],
        "negative_family_extra": neg_info["family_extra"],
        "negative_matched_tags": neg_info["matched_tags"],
    }


def analyze_video(video_path, every_sec=0.5, max_frames=16, weight=1.3, expect_people=None, family="anima"):
    frames, fps = extract_frames(video_path, every_sec, max_frames)
    per = []
    for t, fr in frames:
        r, k, s = analyze_image(fr, weight, expect_people=expect_people, family=family)
        per.append({"t": t, "status": r["status"], "prompt": r.get("prompt"),
                    "action_prompt": r.get("action_prompt"),
                    "failed": r.get("failed", []), "warnings": r.get("warnings", [])})
    merged = []
    for e in per:
        if merged and e["prompt"] and merged[-1]["prompt"] == e["prompt"]:
            merged[-1]["t_end"] = e["t"]
        else:
            merged.append({"t_start": e["t"], "t_end": e["t"], "status": e["status"], "prompt": e["prompt"],
                           "failed": e["failed"]})
    return {"fps": fps, "frames_sampled": len(frames), "per_frame": per, "merged": merged}
