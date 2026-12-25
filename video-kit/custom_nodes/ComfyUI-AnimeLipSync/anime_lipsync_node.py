import os
import numpy as np
import torch
import scipy.ndimage as ndi
import onnxruntime as ort
from PIL import Image, ImageDraw, ImageFilter

_MODEL_PATH = os.path.join(os.path.dirname(__file__), "models", "anime_face_detect.onnx")
_ORT_SESSION = None


def _get_detector():
    global _ORT_SESSION
    if _ORT_SESSION is None:
        if not os.path.exists(_MODEL_PATH):
            raise FileNotFoundError(f"Anime face ONNX model not found: {_MODEL_PATH}")
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = max(1, min(8, os.cpu_count() or 4))
        _ORT_SESSION = ort.InferenceSession(_MODEL_PATH, sess_options=opts, providers=["CPUExecutionProvider"])
    return _ORT_SESSION


def _detect_face_box(sess, frame_u8, prev_box=None, hold_missing=True):
    """Detect primary 2D anime face bbox [x1, y1, x2, y2] via YOLOv8 anime_face_detect v1.4 ONNX."""
    H, W = frame_u8.shape[:2]
    scale = min(640.0 / W, 640.0 / H)
    nw, nh = int(round(W * scale)), int(round(H * scale))
    px, py = (640 - nw) // 2, (640 - nh) // 2

    canvas = Image.new("RGB", (640, 640), (114, 114, 114))
    canvas.paste(Image.fromarray(frame_u8).resize((nw, nh), Image.Resampling.BILINEAR), (px, py))
    inp = np.array(canvas, dtype=np.float32).transpose(2, 0, 1)[None] / 255.0

    out = sess.run(None, {sess.get_inputs()[0].name: inp})[0]
    if out.shape[1] < out.shape[2]:
        out = out.transpose(0, 2, 1)
    preds = out[0]  # (8400, 5): cx, cy, bw, bh, conf

    valid = preds[preds[:, 4] > 0.25]
    if len(valid) == 0:
        return prev_box if hold_missing else None

    # Convert candidates to pixel coordinates and pick highest-confidence (with gentle continuity bias to prev_box)
    cxs = (valid[:, 0] - px) / scale
    cys = (valid[:, 1] - py) / scale
    bws = valid[:, 2] / scale
    bhs = valid[:, 3] / scale
    confs = valid[:, 4]

    if prev_box is not None:
        pcx = 0.5 * (prev_box[0] + prev_box[2])
        pcy = 0.5 * (prev_box[1] + prev_box[3])
        pw = max(20.0, prev_box[2] - prev_box[0])
        dists = np.hypot(cxs - pcx, cys - pcy) / pw
        scores = confs - 0.18 * dists
        idx = int(np.argmax(scores))
    else:
        # Prefer prominent confident face (confidence * sqrt(area))
        areas = np.maximum(1.0, bws * bhs)
        scores = confs * np.power(areas / (W * H), 0.20)
        idx = int(np.argmax(scores))

    cx, cy, bw, bh = float(cxs[idx]), float(cys[idx]), float(bws[idx]), float(bhs[idx])
    return np.array([cx - bw * 0.5, cy - bh * 0.5, cx + bw * 0.5, cy + bh * 0.5], dtype=np.float32)


def _refine_chin_y(frame_u8, box, prev_chin=None):
    """Refine exact chin contour inside lower region of detected anime face box."""
    H, W = frame_u8.shape[:2]
    x1, y1, x2, y2 = box
    bw = max(16.0, x2 - x1)
    bh = max(16.0, y2 - y1)
    cx = 0.5 * (x1 + x2)

    # Default geometric chin estimate (v1.4_s box bottom y2 sits ~5-8% below true chin contour)
    est_chin = y2 - 0.055 * bh
    center_y = prev_chin if prev_chin is not None else est_chin

    half_w = max(6, int(round(bw * 0.10)))
    sx0 = int(np.clip(round(cx) - half_w, 0, W - 4))
    sx1 = int(np.clip(round(cx) + half_w + 1, sx0 + 4, W))
    strip = frame_u8[:, sx0:sx1, :].astype(np.float32)
    luma_s = ndi.gaussian_filter1d(strip.mean(axis=(1, 2)), 1.0)
    warm_s = ndi.gaussian_filter1d((strip[:, :, 0] - strip[:, :, 2]).mean(axis=1), 1.5)

    win_r = max(8, int(round(bh * 0.12)))
    y_lo = max(int(round(y1 + bh * 0.65)), int(round(center_y - win_r)), 16)
    y_hi = min(int(round(y2 + bh * 0.06)), int(round(center_y + win_r)), H - 17)
    if y_hi <= y_lo:
        return float(est_chin)

    pad = max(8, int(round(bh * 0.10)))
    best_y, best_score = float(est_chin), -1e9
    for y in range(y_lo, y_hi + 1):
        a0 = max(0, y - pad)
        a1 = max(a0 + 1, y - 3)
        b0 = min(H - 2, y + 3)
        b1 = min(H - 1, y + pad)
        above_luma = luma_s[a0:a1].mean()
        above_warm = warm_s[a0:a1].mean()
        at_dip = above_luma - luma_s[y]
        warm_drop = above_warm - warm_s[b0:b1].mean()
        # Keep pulled gently toward geometric box chin and temporal continuity
        prior = -0.14 * abs(y - center_y) - 0.10 * abs(y - est_chin)
        score = 1.15 * at_dip + 0.85 * warm_drop + prior
        if score > best_score:
            best_score = score
            best_y = float(y)
    return best_y


def _analyze_audio_visemes(audio_dict, n_frames, fps):
    """Extract smooth frame-aligned 2D anime mouth open/width curves from ComfyUI AUDIO tensor."""
    wf = audio_dict["waveform"]  # (B, C, T)
    sr = int(audio_dict["sample_rate"])
    if isinstance(wf, torch.Tensor):
        mono = wf[0].mean(dim=0).detach().cpu().float().numpy()
    else:
        mono = np.asarray(wf, dtype=np.float32)
        if mono.ndim > 1:
            mono = mono.reshape(-1, mono.shape[-1]).mean(axis=0)

    hop = sr / float(fps)
    win_n = max(128, int(round(sr * 0.065)))
    rms_arr = np.zeros(n_frames, dtype=np.float32)
    bright_arr = np.zeros(n_frames, dtype=np.float32)

    for i in range(n_frames):
        center = int(round((i + 0.5) * hop))
        i0 = max(0, center - win_n // 2)
        i1 = min(len(mono), i0 + win_n)
        seg = mono[i0:i1]
        if len(seg) < 64:
            continue
        rms_arr[i] = float(np.sqrt(np.mean(seg ** 2)))
        spec = np.abs(np.fft.rfft(seg * np.hanning(len(seg)))) ** 2
        freqs = np.fft.rfftfreq(len(seg), 1.0 / sr)
        f1 = spec[(freqs >= 250) & (freqs < 1050)].sum() + 1e-9
        f2 = spec[(freqs >= 1050) & (freqs < 3400)].sum() + 1e-9
        bright_arr[i] = float(f2 / (f1 + f2))

    active = rms_arr[rms_arr > 0.012]
    ref_rms = float(np.percentile(active, 90)) if len(active) > 3 else 0.15
    noise_floor = max(0.014, ref_rms * 0.14)

    open_raw = np.clip((rms_arr - noise_floor) / (ref_rms - noise_floor + 1e-6), 0.0, 1.15)
    open_raw = np.power(np.clip(open_raw, 0.0, 1.0), 0.72)

    open_sm = np.zeros_like(open_raw)
    cur = 0.0
    for i in range(n_frames):
        target = open_raw[i]
        alpha = 0.76 if target > cur else 0.56
        cur = cur + alpha * (target - cur)
        open_sm[i] = cur
    open_sm[open_sm < 0.08] = 0.0

    bright_sm = ndi.gaussian_filter1d(bright_arr, sigma=0.8)
    if np.any(open_sm > 0.1):
        b_lo, b_hi = np.percentile(bright_sm[open_sm > 0.1], [15, 85])
    else:
        b_lo, b_hi = 0.2, 0.6
    width_ratio = 0.68 + 0.44 * np.clip((bright_sm - b_lo) / (b_hi - b_lo + 1e-6), 0.0, 1.0)
    return open_sm, width_ratio


def _fit_audio_to_video(audio_dict, n_frames, fps):
    """Trim or zero-pad ComfyUI AUDIO cleanly to exact video length (n_frames / fps)."""
    wf = audio_dict["waveform"].clone()  # (B, C, T)
    sr = int(audio_dict["sample_rate"])
    target_samples = int(round((n_frames / float(fps)) * sr))
    cur_samples = wf.shape[-1]
    if cur_samples > target_samples:
        wf = wf[:, :, :target_samples]
        fade = min(int(sr * 0.02), target_samples // 4)
        if fade > 0:
            ramp = torch.linspace(1.0, 0.0, fade, dtype=wf.dtype, device=wf.device)
            wf[:, :, -fade:] *= ramp
    elif cur_samples < target_samples:
        pad = torch.zeros((wf.shape[0], wf.shape[1], target_samples - cur_samples), dtype=wf.dtype, device=wf.device)
        wf = torch.cat([wf, pad], dim=-1)
    return {"waveform": wf, "sample_rate": sr}


def _paint_anime_mouth(frame_u8, cx, cy, chin_y, open_amt, width_ratio, style="shy_cute", face_scale=1.0, compact=False):
    """Palette-adaptive pure 2D anime mouth clean-plate + 4x supersampled renderer."""
    H, W = frame_u8.shape[:2]
    out = frame_u8.astype(np.float32).copy()

    # Generous clean-plate erase oval (erases any wide native smile while hard-clamped above chin!)
    rx_e = max(12, int(round(27.0 * face_scale)))
    ry_e = max(8, int(round(14.5 * face_scale)))
    if compact:
        rx_e = max(4, round(15 * face_scale))
        ry_e = max(3, round(10 * face_scale))
    x0 = max(2, int(round(cx)) - rx_e - 8)
    x1 = min(W - 2, int(round(cx)) + rx_e + 9)
    y0 = max(2, int(round(cy)) - ry_e - 8)
    y1 = min(H - 2, int(round(cy)) + ry_e + 9)
    if x1 - x0 < 12 or y1 - y0 < 12:
        return frame_u8

    patch = out[y0:y1, x0:x1]
    ph, pw = patch.shape[:2]
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    dist = ((xx - cx) / rx_e) ** 2 + ((yy - cy) / ry_e) ** 2

    # Sample clean cheek skin strictly above chin_y - 2px
    ring_mask = (dist > 1.05) & (dist < 2.35) & (yy < chin_y - 2.0)
    if ring_mask.sum() >= 12:
        ring_luma = patch.mean(axis=2)
        skin_ring = ring_mask & (ring_luma > np.percentile(ring_luma[ring_mask], 35))
    else:
        skin_ring = ring_mask

    if skin_ring.sum() >= 10:
        pts_x = (xx[skin_ring] - cx) / rx_e
        pts_y = (yy[skin_ring] - cy) / ry_e
        A = np.stack([pts_x, pts_y, np.ones_like(pts_x)], axis=1)
        clean_skin = np.zeros_like(patch)
        gx = (xx - cx) / rx_e
        gy = (yy - cy) / ry_e
        for ch in range(3):
            coef, _, _, _ = np.linalg.lstsq(A, patch[skin_ring, ch], rcond=None)
            clean_skin[:, :, ch] = np.clip(coef[0] * gx + coef[1] * gy + coef[2], 0, 255)
        skin_mean = clean_skin[ph // 2, pw // 2]
    else:
        skin_mean = np.array([248.0, 224.0, 215.0], dtype=np.float32)
        clean_skin = np.broadcast_to(skin_mean, patch.shape).copy()

    # Soft erase alpha strictly clamped above chin contour!
    chin_guard = np.clip(((chin_y - 2.5) - yy) / 3.0, 0.0, 1.0)
    softness = 2.2
    if compact:
        # Keep the jaw silhouette out of the erase brush on small profile faces.
        local = patch.mean(axis=2)
        protect = (local < skin_mean.mean() * .70) & (dist > .58)
        chin_guard *= 1.0 - ndi.gaussian_filter(protect.astype(np.float32), .55)
        softness = max(.55, face_scale)
    erase_alpha = ndi.gaussian_filter(np.clip((1.0 - dist) * 2.5, 0.0, 1.0), sigma=softness) * chin_guard
    patch_clean = patch * (1.0 - erase_alpha[:, :, None]) + clean_skin * erase_alpha[:, :, None]

    # Palette-adaptive watercolor/cel anime colors derived directly from character's skin tone
    line_col = tuple(int(np.clip(c, 0, 255)) for c in (skin_mean * np.array([0.56, 0.42, 0.42])))
    cavity_top = np.clip(skin_mean * np.array([0.82, 0.50, 0.52]), 0, 255)
    cavity_bot = np.clip(skin_mean * np.array([0.96, 0.68, 0.68]), 0, 255)

    SS = 4
    canvas = Image.new("RGBA", (pw * SS, ph * SS), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)
    mcx = (cx - x0) * SS
    mcy = (cy - y0) * SS

    if open_amt < 0.08:
        mw = (7.2 if style == "shy_cute" else (10.2 if style == "cheerful" else 8.5)) * face_scale * SS
        mh = (2.1 if style == "shy_cute" else (3.5 if style == "cheerful" else 2.6)) * face_scale * SS
        bbox = [mcx - mw, mcy - mh * 1.35, mcx + mw, mcy + mh * 0.9]
        draw.arc(bbox, start=15, end=165, fill=line_col + (215,), width=max(2, int(1.3 * face_scale * SS)))
    else:
        base_w = (9.2 if style == "shy_cute" else (11.2 if style == "cheerful" else 10.0)) * face_scale
        base_h = (8.6 if style == "shy_cute" else (10.6 if style == "cheerful" else 9.2)) * face_scale
        # Keep mouth strictly above chin
        max_rh = max(3.5, (chin_y - 3.5) - cy)
        rw = (base_w * (0.58 + 0.44 * open_amt) * width_ratio) * SS
        rh = min(max_rh, base_h * (0.28 + 0.76 * open_amt)) * SS

        pts = []
        for k in range(36):
            ang = 2 * np.pi * k / 36.0
            ca, sa = np.cos(ang), np.sin(ang)
            if sa < 0:
                py = mcy + sa * rh * (0.62 if style == "cheerful" else 0.78)
            else:
                py = mcy + sa * rh * 1.02
            px = mcx + ca * rw * (1.0 - 0.08 * max(0.0, sa))
            pts.append((px, py))

        mask_img = Image.new("L", (pw * SS, ph * SS), 0)
        ImageDraw.Draw(mask_img).polygon(pts, fill=255)
        m_arr = np.array(mask_img, dtype=np.float32) / 255.0

        gy_ss = np.linspace(0, 1, ph * SS, dtype=np.float32)[:, None]
        top_y = max(0.0, (mcy - rh) / (ph * SS))
        bot_y = min(1.0, (mcy + rh) / (ph * SS))
        t_grad = np.clip((gy_ss - top_y) / (bot_y - top_y + 1e-6), 0.0, 1.0)
        t_tongue = np.clip((t_grad - 0.40) / 0.45, 0.0, 1.0)
        grad_rgb = cavity_top[None, None, :] * (1.0 - t_tongue[:, :, None]) + cavity_bot[None, None, :] * t_tongue[:, :, None]

        if style == "cheerful" and open_amt > 0.55:
            rim = np.clip((0.24 - t_grad) / 0.12, 0.0, 1.0) * 0.60
            grad_rgb = grad_rgb * (1.0 - rim[:, :, None]) + np.array([255.0, 245.0, 244.0]) * rim[:, :, None]

        cav_rgba = np.zeros((ph * SS, pw * SS, 4), dtype=np.uint8)
        cav_rgba[:, :, :3] = np.clip(grad_rgb, 0, 255).astype(np.uint8)
        cav_rgba[:, :, 3] = np.clip(m_arr * 240.0, 0, 255).astype(np.uint8)
        canvas = Image.alpha_composite(canvas, Image.fromarray(cav_rgba, "RGBA"))

        draw2 = ImageDraw.Draw(canvas)
        lw_top = max(2, int(1.30 * face_scale * SS))
        lw_bot = max(1, int(0.82 * face_scale * SS))
        draw2.line(pts[18:] + [pts[0]], fill=line_col + (225,), width=lw_top, joint="curve")
        draw2.line(pts[0:19], fill=line_col + (125,), width=lw_bot, joint="curve")

    mouth_rgba = canvas.resize((pw, ph), Image.Resampling.LANCZOS).filter(ImageFilter.GaussianBlur(radius=0.45))
    ma = np.array(mouth_rgba, dtype=np.float32)
    alpha = (ma[:, :, 3:4] / 255.0) * chin_guard[:, :, None]
    comp = patch_clean * (1.0 - alpha) + ma[:, :, :3] * alpha
    out[y0:y1, x0:x1] = np.clip(comp, 0, 255)
    return out.astype(np.uint8)


def _mouth_anchor(frame, box):
    """Find the short lip stroke between the nose and chin, including off-centre profiles."""
    x1, y1, x2, y2 = box
    width, height = x2 - x1, y2 - y1
    if min(width, height) < 28:
        return None
    chin = _refine_chin_y(frame, box)
    cx, cy = (x1 + x2) / 2, chin - height * .165
    x = max(0, int(cx - .28 * width))
    y = max(0, int(cy - .14 * height))
    crop = frame[y:round(chin), x:round(cx + .28 * width)].astype(np.float32)
    if min(crop.shape[:2]) < 8:
        return None
    gray = crop.mean(axis=2)
    # A dark mouth stroke has lighter skin both above and below. A hair or
    # jaw boundary generally has only one bright side.
    score = np.zeros_like(gray)
    for offset in [max(1, round(height * f)) for f in (.035, .070, .11)]:
        mid = score[offset:-offset]
        contrast = np.minimum(gray[:-2*offset], gray[2*offset:]) - gray[offset:-offset]
        np.maximum(mid, contrast, out=mid)
    dots, _ = ndi.label(score > 7., structure=np.ones((3, 3)))
    best = None
    best_quality = 0
    for label, region in enumerate(ndi.find_objects(dots), 1):
        ys, xs = region
        w, h = xs.stop - xs.start, ys.stop - ys.start
        if w < max(3, .045 * width) or w > .35 * width or h > .24 * height or h > 1.45 * w:
            continue
        weights = np.minimum(score[region], 42.) * (dots[region] == label)
        ry, rx = ndi.center_of_mass(weights)
        px, py = x + xs.start + rx, y + ys.start + ry
        if abs(px - cx) > width * .2 or abs(py - cy) > height * .096:
            continue
        distance = abs(px - cx) / width + abs(py - cy) / height
        quality = weights.sum() / (1 + distance * 5)
        if quality > best_quality:
            best = (px, py, chin, float(width))
            best_quality = quality
    return best


def _mouth_track(images):
    sess = _get_detector()
    previous = None
    track = []
    for frame in images:
        box = _detect_face_box(sess, frame, previous, hold_missing=False)
        point = _mouth_anchor(frame, box) if box is not None else None
        track.append(point)
        previous = box
    # Smooth landmark jitter within a continuous track. Never copy a face into
    # missing frames or smooth across a cut.
    for i, p in enumerate(track):
        if p is None or i == 0 or i == len(track) - 1:
            continue
        left, right = track[i-1], track[i+1]
        if left is None or right is None:
            continue
        if max(np.hypot(q[0]-p[0], q[1]-p[1]) for q in (left, right)) < .15 * p[3]:
            track[i] = tuple(.25 * a + .5 * b + .25 * c for a,b,c in zip(left, p, right))
    return track


class AnimeAudioLipSync:
    """
    Ultra-fast (1-2s, 0 extra VRAM) 2D Anime Audio Lip-Sync node for ComfyUI.
    Uses a 42MB ONNX 2D anime face detector + chin-contour tracker + palette-adaptive
    pure 2D anime mouth renderer. Zero realistic human teeth, works directly on any
    08-I2V full-body action video!
    """

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "images": ("IMAGE",),
                "enable_lipsync": ("BOOLEAN", {"default": True, "label_on": "开启配音对口型", "label_off": "关闭（纯无声动作）"}),
                "fps": ("FLOAT", {"default": 16.0, "min": 1.0, "max": 60.0, "step": 0.5}),
                "mouth_style": (["shy_cute", "cheerful", "gentle"], {"default": "shy_cute"}),
                "mouth_size": ("FLOAT", {"default": 1.0, "min": 0.6, "max": 1.5, "step": 0.05}),
                "mouth_y_offset": ("FLOAT", {"default": 0.0, "min": -20.0, "max": 20.0, "step": 0.5}),
            },
            "optional": {
                "audio": ("AUDIO",),
            },
        }

    RETURN_TYPES = ("IMAGE", "AUDIO")
    RETURN_NAMES = ("images", "audio")
    FUNCTION = "run"
    CATEGORY = "video/anime"

    @staticmethod
    def preview_position(image, offset_x, offset_y):
        frame = (image[0, ..., :3].cpu().numpy() * 255).round().clip(0, 255).astype(np.uint8)
        anchor = _mouth_track([frame])[0]
        if anchor is None:
            return image[:1], "首帧嘴位不明确 · 无法可靠定位的帧保留原画与配音"
        x, y, _, width = anchor
        x, y = round(x + offset_x), round(y + offset_y)
        r = max(24, round(.65 * width))
        face = Image.fromarray(frame).crop((x-r, y-r, x+r, y+r)).resize((320, 320), Image.Resampling.LANCZOS)
        draw = ImageDraw.Draw(face)
        for a, b in ((136, 151), (169, 184)):
            draw.line((a, 160, b, 160), fill=(18, 246, 204), width=2)
            draw.line((160, a, 160, b), fill=(18, 246, 204), width=2)
        return torch.from_numpy(np.array(face))[None].float() / 255, f"首帧嘴位 ({x}, {y}) · 十字中心应落在嘴唇上"

    @staticmethod
    def animate(images, audio, fps, style, size, offset_x, offset_y):
        count = len(images)
        frames = (images[..., :3].cpu().numpy() * 255).round().clip(0, 255).astype(np.uint8)
        positions = _mouth_track(frames)
        openings, widths = _analyze_audio_visemes(audio, count, fps)
        result = images.clone()
        applied = 0
        for i, p in enumerate(positions):
            if p is None:
                continue
            x, y, chin, width = p
            mouth = _paint_anime_mouth(
                frames[i], x + offset_x, y + offset_y, chin, float(openings[i]),
                float(widths[i]), style, width / 118 * size, compact=True,
            )
            result[i, ..., :3] = torch.from_numpy(mouth).float() / 255
            applied += 1
        note = f"轻量对口型 · 已定位 {applied}/{count} 帧"
        if applied < count:
            note += f"\n{count-applied} 帧嘴位不明确，保留原画和配音。"
        return result, note

    def run(self, images, enable_lipsync, fps, mouth_style, mouth_size, mouth_y_offset, audio=None):
        if (not enable_lipsync) or (audio is None):
            return (images, None)

        # images: torch Tensor [N, H, W, 3] in [0, 1]
        imgs_np = np.clip(images.detach().cpu().numpy() * 255.0, 0, 255).astype(np.uint8)
        N, H, W = imgs_np.shape[:3]

        sess = _get_detector()
        boxes = []
        prev_box = None
        for t in range(N):
            b = _detect_face_box(sess, imgs_np[t], prev_box)
            if b is not None:
                prev_box = b
            boxes.append(b)

        # Backfill any early None frames if face appeared later
        first_valid = next((b for b in boxes if b is not None), None)
        if first_valid is None:
            print("[AnimeAudioLipSync] Warning: no anime face detected; returning original frames with audio.")
            return (images, _fit_audio_to_video(audio, N, fps))
        for t in range(N):
            if boxes[t] is None:
                boxes[t] = first_valid

        boxes_arr = np.stack(boxes, axis=0)  # (N, 4)
        for col in range(4):
            boxes_arr[:, col] = ndi.gaussian_filter1d(boxes_arr[:, col], sigma=1.4)

        chins = np.zeros(N, dtype=np.float32)
        prev_chin = None
        for t in range(N):
            chins[t] = _refine_chin_y(imgs_np[t], boxes_arr[t], prev_chin)
            prev_chin = chins[t]
        chins = ndi.gaussian_filter1d(chins, sigma=1.2)

        open_sm, width_r = _analyze_audio_visemes(audio, N, fps)

        out_np = np.empty_like(imgs_np)
        for t in range(N):
            x1, y1, x2, y2 = boxes_arr[t]
            bw = max(20.0, float(x2 - x1))
            bh = max(20.0, float(y2 - y1))
            cx = 0.5 * float(x1 + x2)
            # Standard 2D anime mouth sits ~16.5% of face height above chin contour
            cy = float(chins[t]) - 0.165 * bh + float(mouth_y_offset)
            fscale = (bw / 118.0) * float(mouth_size)
            out_np[t] = _paint_anime_mouth(
                imgs_np[t], cx, cy, float(chins[t]),
                float(open_sm[t]), float(width_r[t]),
                style=mouth_style, face_scale=fscale,
            )

        out_tensor = torch.from_numpy(out_np.astype(np.float32) / 255.0)
        fitted_audio = _fit_audio_to_video(audio, N, fps)
        return (out_tensor, fitted_audio)


NODE_CLASS_MAPPINGS = {
    "AnimeAudioLipSync": AnimeAudioLipSync,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "AnimeAudioLipSync": "🎙️ 2D 动漫轻量音频对口型 (1秒直出)",
}
