"""CPU character masks for Anima, with optional wrist and hand preservation."""

import re

import numpy as np
from scipy import ndimage as ndi
import torch
import torch.nn.functional as F

import folder_paths
from comfy_api.latest import ComfyExtension, io, ui


AUTO = "自动识别 · 保留手势"
FULL = "自动识别 · 包含手部"
MANUAL = "使用手绘蒙版"
POSE_MODEL = "rtmpose-m_simcc-body7_pt-body7_420e-256x192-e48f03d0_20230504.onnx"


def cpu_session(folder, name):
    import onnxruntime as ort
    options = ort.SessionOptions()
    options.intra_op_num_threads = 4
    options.inter_op_num_threads = 1
    options.log_severity_level = 3
    path = folder_paths.get_full_path_or_raise(folder, name)
    return ort.InferenceSession(path, sess_options=options, providers=["CPUExecutionProvider"])


def segment(session, image):
    # Fit the source inside IS-Net's square RGB input, then undo the padding.
    spec = session.get_inputs()[0]
    size = spec.shape[-1]
    height, width = image.shape[:2]
    scale = size / max(height, width)
    h, w = max(1, round(height * scale)), max(1, round(width * scale))
    top, left = (size - h) // 2, (size - w) // 2
    pixels = image.movedim(-1, 0).unsqueeze(0)
    xs = np.zeros((1, 3, size, size), dtype=np.float32)
    xs[:, :, top:top+h, left:left+w] = F.interpolate(pixels, (h, w), mode="bilinear", align_corners=False).numpy()
    pred = session.run(None, {spec.name: xs})[0]
    mask = torch.from_numpy(pred)[:, :, top:top+h, left:left+w]
    return F.interpolate(mask, (height, width), mode="bilinear", align_corners=False)[0, 0].clamp_(0, 1)


def person_box(mask, threshold):
    rows = torch.where(mask.amax(dim=1) >= threshold)[0]
    cols = torch.where(mask.amax(dim=0) >= threshold)[0]
    if not rows.numel():
        raise ValueError("没有识别到清晰人物，请在原图上绘制蒙版并选择“使用手绘蒙版”。")
    return int(cols[0]), int(rows[0]), int(cols[-1]) + 1, int(rows[-1]) + 1


def character_mask(session, pixels):
    score = segment(session, pixels)
    x0, y0, x1, y1 = person_box(score, 0.70)
    pad = int((max(x1 - x0, y1 - y0) - 1) * 0.12)
    rows = slice(max(0, y0 - pad), y1 + pad)
    cols = slice(max(0, x0 - pad), x1 + pad)
    crop = pixels[rows, cols]
    # Recheck the person at a closer scale to suppress nearby furniture.
    if crop.shape != pixels.shape:
        refined = segment(session, crop)
        score[rows, cols] = (score[rows, cols] * refined).sqrt()
    return ((score - 0.59) / 0.18).clamp_(0, 1)


def keypoints(session, pixels, bounds):
    # RTMPose SimCC uses a centered 192 x 256 crop with 25% padding.
    x0, y0, x1, y1 = bounds
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    crop_h = max(y1 - y0, (x1 - x0) * 4 / 3) * 1.25
    crop_w = crop_h * 0.75
    h, w = pixels.shape[:2]
    xs = ((torch.arange(192) / 192 - 0.5) * crop_w + cx) * 2 / (w - 1) - 1
    ys = ((torch.arange(256) / 256 - 0.5) * crop_h + cy) * 2 / (h - 1) - 1
    grid = torch.stack(torch.meshgrid(xs, ys, indexing="xy"), dim=-1)
    rgb = F.grid_sample(pixels.permute(2, 0, 1)[None], grid[None], align_corners=True)[0]
    mean = np.array([123.675, 116.28, 103.53], np.float32)[:, None, None]
    std = np.array([58.395, 57.12, 57.375], np.float32)[:, None, None]
    data = (rgb.numpy() * 255 - mean) / std
    sx, sy = session.run(None, {session.get_inputs()[0].name: data[None]})
    x = (sx[0].argmax(1) / sx.shape[-1] - 0.5) * crop_w + cx
    y = (sy[0].argmax(1) / sy.shape[-1] - 0.5) * crop_h + cy
    return np.stack((x, y, np.minimum(sx[0].max(1), sy[0].max(1))), axis=-1)


def protect_hands(mask, joints):
    for shoulder, elbow, wrist in ((5, 7, 9), (6, 8, 10)):
        a, b, c = joints[[shoulder, elbow, wrist]]
        if min(b[2], c[2]) < 0.45:
            continue
        forearm = c[:2] - b[:2]
        length = np.linalg.norm(forearm)
        if length < 1:
            continue
        dx, dy = forearm / length
        arm = max(length, 0.85 * np.linalg.norm(b[:2] - a[:2])) if a[2] > 0.45 else length
        x0, y0 = max(0, int(c[0] - arm)), max(0, int(c[1] - arm))
        x1 = min(mask.shape[1], int(c[0] + arm) + 1)
        y1 = min(mask.shape[0], int(c[1] + arm) + 1)
        if x1 <= x0 or y1 <= y0:
            continue
        # Preserve a soft-ended region from the wrist toward the fingertips.
        y = torch.arange(y0, y1, dtype=torch.float32)[:, None] - c[1]
        x = torch.arange(x0, x1, dtype=torch.float32)[None, :] - c[0]
        along = dx * x + dy * y
        across = dx * y - dy * x
        distal = (along - arm * 0.48).clamp_min(0)
        inside = torch.minimum(along + arm * 0.055, arm * 0.39 - torch.sqrt(across.square() + distal.square()))
        mask[y0:y1, x0:x1] *= 1 - (inside / (arm * 0.04)).clamp(0, 1)
    return mask


# Explicit colors anchor the inpaint input. No target color means no recoloring.
COLORS = {
    "black 黑": (31, 30, 42), "white 白": (223, 224, 238),
    "grey gray 灰": (132, 132, 148), "silver 银": (180, 188, 207),
    "blonde blond golden gold 金": (222, 177, 93), "amber 琥珀": (192, 115, 36),
    "orange 橙": (204, 101, 45), "ginger auburn 赤褐": (148, 65, 42),
    "brown 棕 褐": (108, 68, 54), "chestnut 栗": (125, 71, 55),
    "red 红": (179, 45, 54), "pink 粉 粉红": (221, 118, 157),
    "purple violet 紫": (110, 68, 157), "lavender 浅紫": (167, 141, 213),
    "navy 深蓝 藏蓝": (35, 49, 88), "blue 蓝": (53, 89, 173),
    "aqua cyan 水蓝 青": (62, 174, 198), "teal 青绿": (27, 122, 132),
    "green 绿": (50, 128, 83), "yellow 黄": (227, 189, 59),
}
PALETTE = {name: rgb for aliases, rgb in COLORS.items() for name in aliases.split()}


def target_color(text, hair):
    text = text.lower().replace("_", " ").replace("-", " ")
    part = r"hair\b(?!\s*(?:clip|band|ornament|accessor|ribbon|bow|pin|tie))|头?发" if hair else r"eyes?\b(?!\s*(?:shadow|liner))|眼睛?|瞳"
    match = re.search(r"(dark |light |深|浅)?(" + "|".join(sorted(PALETTE, key=len, reverse=True)) +
                      r")(?:色)?\s*(?:(?:long|short|straight|curly|wavy|silky)\s+|长|短|卷|直)*(?:" + part + ")", text)
    if not match:
        return None
    shade, name = match.groups()
    if shade in ("dark ", "深") and name in ("blue", "蓝"):
        name, shade = "navy", None
    rgb = np.array(PALETTE[name], dtype=np.float32) / 255
    if shade in ("dark ", "深"):
        return rgb * 0.62
    if shade in ("light ", "浅"):
        return rgb * 0.6 + 0.4
    return rgb


def ramp(x):
    return np.clip(x, 0., 1.)


def face_coordinates(joints, shape):
    nose, left, right, ear_l, ear_r = joints[:5]
    if nose[2] < .43 or min(left[2], right[2]) < .4:
        return None
    eyes = np.array([left[:2], right[:2]])
    ears = np.array([ear_l[:2], ear_r[:2]])
    good = joints[3:5, 2] >= .43
    delta = eyes[0] - eyes[1]
    spread = np.linalg.norm(delta)
    span = np.linalg.norm(ears - nose[:2], axis=1)
    unit = max(spread * 1.32, span[good].max(initial=0))
    if unit < 10 or unit > max(shape) * .45:
        return None
    # A profile's far eye is foreshortened. The visible ear locates the near eye.
    if good.sum() == 1 and spread < unit * .65:
        near = int(good.argmax())
        eyes[near] = .4 * eyes[near] + .6 * (nose[:2] * .54 + ears[near] * .46)
        eyes[1-near] += (eyes[near]-eyes[1-near]) * .11
        head = .35 * nose[:2] + .65 * ears[near]
    else:
        head = eyes.mean(axis=0)
    ex, ey = eyes.mean(axis=0)
    dx, dy = delta / max(1., spread) if spread > unit * .18 else (1., 0.)
    if dx < 0:
        dx, dy = -dx, -dy
    y, x = np.ogrid[:shape[0], :shape[1]]
    x, y = (x.astype(np.float32)-ex)/unit, (y.astype(np.float32)-ey)/unit
    dx, dy = float(dx), float(dy)
    u, v = x*dx + y*dy, y*dx - x*dy
    center = ((head[0]-ex)*dx + (head[1]-ey)*dy)/unit
    half = np.linalg.norm(eyes[0]-eyes[1]) / (2*unit)
    return u, v, float(center), float(half), float(unit)


def gaze_masks(rgb, u, v, center, half, unit):
    # Lock both eyes in source coordinates including the pupils, lids and eye whites.
    across = np.maximum(np.abs(u) - half, 0.)
    dist = np.hypot(across / .30, (v-.045) / .235)
    keep = ramp((1.30 - dist) / .43)
    # Pick colored iris pixels under the lashes, leaving ink and highlights untouched.
    light = rgb.mean(-1)
    chroma = np.ptp(rgb, axis=-1)
    # In profile the far iris is only a few pixels wide. Narrow its footprint
    # to avoid picking up the shadow or a fringe of hair next to the eye.
    far = (u*center < 0) & (abs(center) > .20)
    radius_x = np.where(far, .056, .108).astype(np.float32)
    radius_y = np.where(far, .054, .078).astype(np.float32)
    spot = np.hypot((np.abs(u)-half) / radius_x, (v-.049) / radius_y)
    dark = ramp((.76 - light) / .15) * ramp((light - .13) / .13)
    radius = max(2, round(unit*.097))
    surround = ndi.uniform_filter(light, size=2*radius+1)
    contrast = ramp((surround - light + .01)/.145)
    iris = ramp((1.18-spot)/.46)*dark*ramp(chroma/.18)*contrast
    return keep, iris


def hair_matte(rgb, fg, u, v, center, half, unit, keep, joints):
    # Learn the source hue from the crown, then follow similar connected strands.
    x = np.abs(u - center)
    crown = (x < .51) & (v > -1.12) & (v < -.54) & (fg > .8)
    if crown.sum() < 24:
        return np.zeros_like(fg), fg
    value = rgb.max(-1)
    chroma = rgb / np.maximum(value[..., None], .06)
    ref = np.median(chroma[crown], axis=0)
    brightness = np.median(value[crown])
    color_diff = np.linalg.norm(chroma - ref, axis=-1)
    # Use gravity, not the tilt of the eyes, to follow hair past the shoulders.
    cy, cx = np.unravel_index(np.argmin(u*u + v*v), fg.shape)
    y, col = np.ogrid[:fg.shape[0], :fg.shape[1]]
    vertical = (y.astype(np.float32)-cy) / unit
    horizontal = (col.astype(np.float32)-cx) / unit - center
    head = (x < 1.56) & (vertical < .83)
    # Compare smooth local color strength as well as hue. Folds in a blouse
    # often have the same hue as the hair, at significantly lower saturation.
    sat = np.ptp(chroma, axis=-1)
    size = max(3, 2*round(unit*.025)+1)
    strength = ndi.uniform_filter(sat, size)
    vivid = strength > np.ptp(ref) * .855
    match = (color_diff < .225) & (value < brightness*1.24+.04)
    side = (np.abs(horizontal) > .36) & (vertical < 3.95) & (vertical >= .55)
    strong = (color_diff < .19) & (value < brightness*1.17+.02)
    outer = np.zeros_like(head)
    for shoulder in joints[5:7]:
        if shoulder[2] < .44:
            continue
        offset = (shoulder[0]-cx)/unit-center
        span = max(abs(offset)+.31,.66) + .32*np.maximum((y.astype(np.float32)-shoulder[1])/unit,0.)
        outer |= horizontal * np.sign(offset) > span
    bright_strand = (color_diff < .28) & (strength > np.ptp(ref)*.89)
    below = side & ((strong & vivid) | (outer & match) | bright_strand)
    candidates = (head & (match | bright_strand)) | below
    candidates |= (side | head) & outer & (color_diff < .24) & (sat > np.ptp(ref)*.91)
    width = max(1, round(unit*.018))
    near = ndi.maximum_filter(fg, size=width*6+1)
    candidates &= (v > -2.) & (near > .1)
    candidates &= (keep < .34) | (v < -.075) | (v > .105) | (np.abs(u) > half+.10)
    body = ndi.binary_closing(candidates, iterations=width)
    starts = crown | (head & (np.abs(horizontal) > .37) & (strength > np.ptp(ref)*.91))
    strands = ndi.binary_propagation(starts & body, mask=body)
    matte = ndi.maximum_filter(strands, size=2*width+1).astype(np.float32)
    matte *= ramp((.39-color_diff)/.12) * ramp((value-.045)/.08)
    # Exclude the face and ears using a local skin sample from below the eyes.
    cheek = (np.abs(u) < .22) & (v > .16) & (v < .34) & (fg > .6)
    if cheek.any():
        skin = np.median(rgb[cheek], axis=0)
        if np.linalg.norm(skin - np.median(rgb[crown], axis=0)) > .21:
            close = np.linalg.norm(rgb - skin, axis=-1)
            matte *= ramp((close-.11)/.17)
    matte *= 1-ramp((value-brightness*1.18)/.16) * ramp((np.ptp(ref)*.87-sat)/.09)
    for ex, ey, confidence in joints[3:5]:
        if confidence >= .43:
            ear = np.hypot((col-ex)/(.18*unit), (y-ey)/(.24*unit))
            matte *= 1-ramp((1.20-ear)/.35) * ramp((value-brightness*.97)/.17)
    matte = ndi.gaussian_filter(matte, max(.55, unit*.011))
    # Recover thin saturated flyaways just outside the segmentation edge.
    # These pixels receive color only. Diffusion still uses the original mask.
    # Shadowed locks can have a different hue from the lit crown. Use both
    # references and a continuous edge weight to avoid a dotted color boundary.
    shade = (matte > .9) & (fg > .75) & (vertical > .7)
    if shade.sum() > 24:
        shadow = np.median(chroma[shade], axis=0)
        color_diff = np.minimum(color_diff, np.linalg.norm(chroma-shadow, axis=-1))
    edge = ramp((sat-max(.242, np.ptp(ref)*.56))/.069) * ramp((.254-color_diff)/.095)
    edge *= ramp((.55-fg)*4) * ndi.maximum_filter(matte, size=8*width+1)
    edge *= ramp(ndi.maximum_filter(fg, size=10*width+1)*4)
    return ramp(np.maximum(matte, edge)*1.26), np.maximum(fg, edge)


def tone(rgb, target, area):
    # Retain relative light on individual strands and the original iris texture.
    lum = rgb @ np.array([.299, .587, .114], np.float32)
    core = lum[area > .50]
    if not core.size:
        return rgb
    mid = np.median(core)
    ratio = lum / max(.035, mid)
    color = target * ratio[..., None] ** .84
    highlight = ramp((lum-mid)/max(.05, 1-mid)) ** 1.6
    color = color + (1-color)*highlight[..., None]*.78
    return rgb + (ramp(color)-rgb)*area[..., None]


def guide(rgb, fg, joints, hair, eyes):
    coords = face_coordinates(joints, fg.shape)
    if coords is None:
        return rgb, fg, fg, np.zeros_like(fg)
    u, v, center, half, unit = coords
    keep, iris = gaze_masks(rgb, u, v, center, half, unit)
    if eyes is not None:
        # Preserve pupil luminance, especially in the foreshortened eye.
        luma = np.array([.299, .587, .114], dtype=np.float32)
        tinted = ramp((rgb @ luma)[..., None] * eyes / (eyes @ luma))
        rgb = rgb + (tinted-rgb) * (iris*keep*fg*.84)[..., None]
    redraw = fg * (1-keep)
    strands, expanded = hair_matte(rgb, fg, u, v, center, half, unit, keep, joints)
    support = fg
    if hair is not None:
        support = expanded
        rgb = tone(rgb, hair, strands*np.maximum(ramp(fg*3), support)*(1-iris))
        # Preserve fine locks below the ears, allowing more change at the crown.
        redraw *= 1 - strands * (.10 + .36*ramp((v-.13)/.6))
    return rgb, redraw, support, strands


def cuff_profile(rgb, person, elbow, wrist):
    """Locate the cuff seam in forearm coordinates before the hands are protected."""
    if min(elbow[2], wrist[2]) < .45:
        return None
    axis = elbow[:2] - wrist[:2]
    length = np.linalg.norm(axis)
    if length < 24:
        return None
    dx, dy = axis / length
    radius = round(.36 * length)
    along = np.arange(-radius, round(.72 * length), dtype=np.float32)
    across = np.arange(-radius, radius+1, dtype=np.float32)[:, None]
    xx = wrist[0] + dx*along - dy*across
    yy = wrist[1] + dy*along + dx*across
    grid = (yy, xx)
    fg = ndi.map_coordinates(person, grid, order=1)
    # Only the cross-section attached to this forearm, never a nearby arm.
    valid = fg > .45
    valid[radius:] = np.logical_and.accumulate(valid[radius:], axis=0)
    valid[:radius+1] = np.logical_and.accumulate(valid[radius::-1], axis=0)[::-1]
    proximal = valid[:, (along >= 0) & (along <= .14*length)]
    width = np.median(proximal.sum(0))
    if width < 6 or width >= 1.9*radius:
        return None
    center = np.median((proximal.argmax(0)-proximal[::-1].argmax(0))/2)
    core = np.abs(across[:, 0]-center) < width*.29
    # Find a consistent color step across the wrist, then track the curved seam.
    sample = np.stack([ndi.map_coordinates(c, grid, order=1) for c in rgb.transpose(2, 0, 1)], axis=-1)
    r = max(2, round(.10*width))
    smooth = ndi.uniform_filter(sample, (3, 2*r+1, 1))
    contrast = np.linalg.norm(np.roll(smooth, r+1, 1)-np.roll(smooth, -r-1, 1), axis=-1)
    score = (contrast[core]*valid[core]).mean(0)
    score[np.abs(along) > .16*length] = 0
    peak = score.argmax()
    if score[peak] < .11:
        return None
    window = np.abs(along-along[peak]) <= .22*width
    # Locate the thin outline of the cuff instead of using the coarse wrist joint.
    light = ndi.uniform_filter(sample.mean(-1), (max(1, r), 1))
    seam = along[window][light[:, window].argmin(1)]
    seam = ndi.gaussian_filter1d(ndi.median_filter(seam, size=2*r+1), r*.55)
    distance = along - seam[:, None]
    end = min(2.45*width, length*.48)
    weight = ramp((distance-.22) / max(1.35, .04*width)) * ramp((end-distance)/(.50*end))
    weight *= valid
    reference = valid & (along >= length*.35) & (along <= length*.64)
    if reference.sum() < width:
        return None
    # Skip bare wrists and jewelry if the material does not continue up the arm.
    cloth = valid & (distance > .12*width) & (distance < .45*width)
    if not cloth.any():
        return None

    def color(zone):
        rgb = np.median(sample[zone], axis=0)
        return rgb - rgb.mean()

    if np.linalg.norm(color(reference)-color(cloth)) > .13:
        return None
    # Map the blend back to native coordinates before the final color test.
    # Resampling the skin or a sheet of paper into a cuff gives it a dark rim.
    rows, cols = yy[weight > 0], xx[weight > 0]
    if not len(rows):
        return None
    top, left = max(0, int(rows.min())-1), max(0, int(cols.min())-1)
    rect = np.s_[top:int(rows.max())+2, left:int(cols.max())+2]
    region = rgb[rect]
    y, x = np.ogrid[:region.shape[0], :region.shape[1]]
    x, y = x + (left-wrist[0]), y + (top-wrist[1])
    a, t = y*dx-x*dy+radius, x*dx+y*dy+radius
    alpha = ndi.map_coordinates(weight, (a, t), order=1)
    alpha *= ramp((person[rect]-.35)/.55)
    palm = valid & core[:, None] & (distance < -.10*width) & (distance > -.38*width)
    if palm.any():
        def chroma(value):
            centered = value - value.mean(axis=-1, keepdims=True)
            return centered / np.maximum(np.linalg.norm(centered, axis=-1, keepdims=True), .045)
        skin = chroma(color(palm))
        direction = chroma(color(cloth))-skin
        separation = direction @ direction
        if separation > .0225:
            relative = chroma(region) - skin
            alpha *= ramp(((relative @ direction)/separation - .13) / .36)
    return grid, reference, width, rect, np.clip(a.round().astype(int), 0, len(across)-1), alpha


def match_cuff(image, profile):
    """Transfer the generated sleeve's color by row while retaining the original knit and lighting."""
    grid, reference, width, rect, rows, alpha = profile
    colors = np.stack([ndi.map_coordinates(c, grid, order=1) for c in image.transpose(2, 0, 1)], axis=-1)
    totals = (colors * reference[..., None]).sum(1)
    counts = reference.sum(1).astype(np.float32)
    blur = max(1., width*.10)
    swatch = ndi.gaussian_filter1d(totals, blur, axis=0) / np.maximum(ndi.gaussian_filter1d(counts, blur)[:, None], .01)
    inside = counts > .2*counts.max()
    x = np.arange(len(inside))
    swatch = np.stack([np.interp(x, x[inside], channel[inside]) for channel in swatch.T], axis=1)
    ref = swatch[rows]
    region = image[rect]
    luma = np.array([.299, .587, .114], dtype=np.float32)
    brightness = region @ luma
    target = ref * (brightness/np.maximum(ref @ luma, .045))[..., None]
    region += (ramp(target)-region) * alpha[..., None]


CuffProfiles = io.Custom("ANIMA_CUFFS")


class AnimaCuffMatch(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="AnimaCuffMatch",
            display_name="Anima 袖口跟色（CPU）",
            category="image/mask",
            description="保留手势时，沿原图的袖口边界匹配同一只袖子的颜色。手绘和包含手部模式跳过。",
            inputs=[io.Image.Input("image", display_name="换人成品"),
                    CuffProfiles.Input("profiles", display_name="袖口边界")],
            outputs=[io.Image.Output(display_name="成品")],
        )

    @classmethod
    def execute(cls, image, profiles):
        if not any(profiles):
            return io.NodeOutput(image)
        output = image.cpu().float().clone()
        for pixels, cuffs in zip(output, profiles):
            for profile in cuffs:
                match_cuff(pixels.numpy(), profile)
        return io.NodeOutput(output)


class AnimaCharacterMask(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="AnimaCharacterMask",
            display_name="Anima 人物蒙版（CPU）",
            category="image/mask",
            description="自动识别时保护眼周和视线。蓝框可写 dark blue hair, amber eyes 等常见发色和瞳色。手绘模式使用自己指定的重绘区。",
            has_intermediate_output=True,
            inputs=[
                io.Image.Input("image", display_name="原图"),
                io.Mask.Input("manual_mask", display_name="手绘蒙版", optional=True),
                io.Combo.Input("region", display_name="范围", options=[AUTO, FULL, MANUAL], default=AUTO),
                io.String.Input("character", display_name="新人物", optional=True, force_input=True),
            ],
            outputs=[
                io.Mask.Output(display_name="人物范围"),
                io.Image.Output(display_name="换人底图"),
                io.Mask.Output(display_name="重绘区域"),
                CuffProfiles.Output(display_name="袖口边界"),
                io.Custom("ANIMA_WEAR_REFERENCE").Output(display_name="手臂与袖口定位"),
            ],
        )

    @classmethod
    def execute(cls, image, region, manual_mask=None, character=None):
        profiles = []
        references = []
        if region == MANUAL:
            if manual_mask is None or not manual_mask.any():
                raise ValueError("请右键原图打开蒙版编辑器，涂出要换的部分，或改用自动识别。")
            masks = redraw = manual_mask
            base = image
        else:
            segmenter = cpu_session("background_removal", "isnetis.onnx")
            pose = cpu_session("detection", POSE_MODEL)
            hair = target_color(character or "", True)
            eyes = target_color(character or "", False)
            results, bases, weights = [], [], []
            for pixels in image[..., :3].to(device="cpu", dtype=torch.float32):
                mask = character_mask(segmenter, pixels)
                if region == AUTO:
                    joints = keypoints(pose, pixels, person_box(mask, 0.33))
                    cuffs = [cuff_profile(pixels.numpy(), mask.numpy(), joints[i], joints[i+2]) for i in (7, 8)]
                    arm_points = joints
                    profiles.append(tuple(c for c in cuffs if c is not None))
                    mask = protect_hands(mask, joints)
                if not mask.any():
                    raise ValueError("未找到可替换的区域，请检查原图或改用手绘蒙版。")
                if character is None:  # Existing workflows with only the mask output.
                    results.append(mask)
                    bases.append(pixels)
                    weights.append(mask)
                    continue
                # Refitting the crop after removing the hands gives the face more resolution.
                joints = keypoints(pose, pixels, person_box(mask, .33))
                if region == FULL:
                    arm_points, cuffs = joints, (None, None)
                prepared, weight, support, strands = guide(pixels.numpy(), mask.numpy(), joints, hair, eyes)
                references.append((arm_points, tuple(cuffs), strands))
                if region == AUTO and profiles[-1]:
                    support = support.copy()
                    for _, _, _, rect, _, alpha in profiles[-1]:
                        support[rect] = np.maximum(support[rect], alpha)
                results.append(torch.from_numpy(support))
                bases.append(torch.from_numpy(prepared))
                weights.append(torch.from_numpy(weight))
            masks = torch.stack(results).float()
            base = torch.stack(bases).float()
            redraw = torch.stack(weights).float()
        return io.NodeOutput(masks, base, redraw, tuple(profiles), tuple(references), ui=ui.PreviewMask(masks))


class CharacterMaskExtension(ComfyExtension):
    async def get_node_list(self) -> list[type[io.ComfyNode]]:
        return [AnimaCharacterMask, AnimaCuffMatch]


async def comfy_entrypoint() -> CharacterMaskExtension:
    return CharacterMaskExtension()
