"""CPU frame and audio helpers for local Wan clips."""

import math

import torch
import torch.nn.functional as F

import comfy.utils
from comfy_api.latest import io
from comfy_execution.graph_utils import ExecutionBlocker


SIZE = {
    "方形 576 × 576": (576, 576),
    "横屏 768 × 448": (768, 448),
    "竖屏 448 × 768": (448, 768),
}
AUTO = "自动 · 跟随素材"
PAD = "保留全图 · 补边"
CROP = "居中裁切"


def canvas(images, layout=AUTO):
    if layout in SIZE:
        return SIZE[layout]
    h, w = images.shape[1:3]
    ratio = w / h
    if ratio >= 1.60:
        return 768, 448
    if ratio <= 1 / 1.60:
        return 448, 768
    side = math.sqrt(ratio)
    return 16 * round(36 * side), 16 * round(36 / side)


def fit(images, size, framing=PAD):
    """Use the same aspect-preserving transform for stills, endpoints and clips."""
    w, h = size
    ih, iw = images.shape[1:3]
    images = images[..., :3]
    if (iw, ih) == (w, h):
        return images
    scale = (max if framing == CROP else min)(w / iw, h / ih)
    sw, sh = max(1, round(iw * scale)), max(1, round(ih * scale))
    batch = images.movedim(-1, 1)
    if len(batch) == 1:
        batch = comfy.utils.common_upscale(batch, sw, sh, "lanczos", "disabled")
    else:
        batch = F.interpolate(batch, (sh, sw), mode="bilinear", align_corners=False, antialias=True)
    if framing == CROP:
        x, y = (sw - w) // 2, (sh - h) // 2
        return batch[:, :, y:y + h, x:x + w].movedim(1, -1).contiguous()
    x, y = (w - sw) // 2, (h - sh) // 2
    border = (x, w - sw - x, y, h - sh - y)
    if max(border) > 0:
        if max(border) <= 12:
            batch = F.pad(batch, border, mode="replicate")
        else:
            batch = F.pad(batch, border, value=0.055)
    return batch.movedim(1, -1).contiguous()


def pair(first, last):
    if last is None:
        return first
    gap = first.new_full((1, first.shape[1], 6, 3), .11)
    return torch.cat((first, gap, last), dim=2)


def duration(audio):
    return audio["waveform"].shape[-1] / audio["sample_rate"] if audio is not None else 0.0


def audio_span(waveform, count):
    return F.pad(waveform, (0, count - waveform.shape[-1])) if waveform.shape[-1] < count else waveform[..., :count]


def preview_only(message):
    # Stop at CreateVideo without queuing a sampler or writing a placeholder MP4.
    empty = ExecutionBlocker(None)
    return io.NodeOutput(empty, empty, empty, message)
