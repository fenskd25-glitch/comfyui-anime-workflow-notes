"""10 · Fit two clips to a single frame clock, then cut, dissolve or generate a bridge."""

from dataclasses import dataclass
from fractions import Fraction
import math

import numpy as np
from scipy.signal import resample_poly
import torch

from comfy_api.latest import io, ui

from .common import CROP, PAD, audio_span, canvas, duration, fit, pair, preview_only


CUT, FADE, BRIDGE = "直接拼接", "淡入淡出", "AI 自然过渡"
FOLLOW, FPS16 = "跟随 A", "16 fps"
SPANS = {"短 · 插 11 帧": 13, "标准 · 插 23 帧": 25, "长 · 插 35 帧": 37}
SILENCE, TAPER, ROOM = "保留原声 · 过渡静音", "接缝短淡化", "延续安静环境声"
JoinType = io.Custom("ANIME_JOIN")


@dataclass
class Join:
    a: torch.Tensor
    b: torch.Tensor
    audio_a: dict | None
    audio_b: dict | None
    fps: Fraction
    mode: str
    overlap: int
    insert: int
    sound: str
    preview: bool

    @property
    def start(self):
        return len(self.a) + self.insert - self.overlap

    @property
    def count(self):
        return self.start + len(self.b)


def align_clip(source, fps, size, framing, label, notes):
    images = source.images[..., :3]
    src_rate = Fraction(source.frame_rate)
    n = len(images)
    seconds = n / src_rate
    audio = source.audio
    audio_info = f"{audio['sample_rate']} Hz" if audio is not None else "无声"
    notes.append(f"{label}   {images.shape[2]} × {images.shape[1]}   {float(src_rate):g} fps   "
                 f"{float(seconds):.3f} 秒   {audio_info}")
    count = max(1, round(seconds * fps))
    if src_rate != fps:
        # Sample at frame centres. Preserve the source duration, not its frame count.
        idx = ((torch.arange(count, dtype=torch.float64) + .5) * float(src_rate / fps)).long()
        images = images.index_select(0, idx.clamp_max(n-1))
    images = fit(images, size, framing)
    if audio is not None:
        # AAC can include a partial silent encoder block at the end.
        tail = audio["waveform"][..., round(float(seconds) * audio["sample_rate"]):]
        if tail.shape[-1] and tail.abs().amax() > .003 and duration(audio) > count / fps:
            extra = math.ceil(duration(audio) * fps) - count
            notes.append(f"{label} 音轨偏长 · 用末画面补 {extra} 帧，保留尾音。")
            images = torch.cat([images, images[-1:].expand(extra, -1, -1, -1)])
    return images


def aligned_audio(audio, sr, channels, samples):
    if audio is None:
        return torch.zeros((1, channels, samples))
    wave = audio["waveform"][:1].cpu().float()
    source_rate = int(audio["sample_rate"])
    if source_rate != sr:
        g = math.gcd(sr, source_rate)
        wave = torch.from_numpy(resample_poly(wave.numpy(), sr // g, source_rate // g, axis=-1))
    if wave.shape[1] != channels:
        if wave.shape[1] == 1:
            wave = wave.expand(-1, channels, -1)
        else:
            wave = wave[:, :channels]
    return audio_span(wave, samples)


def room_tone(wave, count, sr):
    """Loop only a quiet, sustained room tone. Reject voiced windows."""
    width = min(wave.shape[-1], round(.20 * sr))
    if width < sr // 12:
        return None
    chunks = wave.unfold(-1, width, max(1, width // 2))
    energy = chunks.square().mean(dim=(0, 1, 3)).sqrt()
    quiet = (energy > 1e-4) & (energy < .01) & (chunks.abs().amax(dim=(0, 1, 3)) < .045)
    if not quiet.any():
        return None
    idx = torch.where(quiet, energy, torch.inf).argmin()
    chunk = chunks[..., idx, :]
    loop = torch.cat([chunk, chunk.flip(-1)], dim=-1)
    return loop.repeat(1, 1, math.ceil(count / (2 * width)))[..., :count]


def mix_audio(edit):
    tracks = [x for x in (edit.audio_a, edit.audio_b) if x is not None]
    if not tracks:
        return None, "两段均无音轨 · 输出无声"
    sr = max(int(audio["sample_rate"]) for audio in tracks)
    channels = min(2, max(audio["waveform"].shape[1] for audio in tracks))

    def sample_at(frame):
        return round(frame * sr / edit.fps)

    end_a, start_b, total = map(sample_at, (len(edit.a), edit.start, edit.count))
    a = aligned_audio(edit.audio_a, sr, channels, end_a)
    b = aligned_audio(edit.audio_b, sr, channels, total - start_b)
    message = "保留两段原声"
    if edit.audio_a is None:
        message = "A 无声 · 已按 A 的时长补静音"
    if edit.audio_b is None:
        message = "B 无声 · 已按 B 的时长补静音"
    if start_b < end_a:
        n = end_a - start_b
        fade = torch.linspace(0., 1., n)
        mixed = torch.lerp(a[..., -n:], b[..., :n], fade)
        wave = torch.cat([a[..., :start_b], mixed, b[..., n:]], dim=-1)
    elif start_b == end_a:
        wave = torch.cat([a, b], dim=-1)
    else:
        n = start_b - end_a
        fill = None
        if edit.sound == ROOM:
            fill = room_tone(a[..., -sr:], n, sr)
            if fill is None:
                fill = room_tone(b[..., :sr], n, sr)
            message += " · 延续轻环境声" if fill is not None else " · 无安静片段，过渡留白"
        if fill is None:
            fill = a.new_zeros((1, channels, n))
        wave = torch.cat([a, fill, b], dim=-1)
        if edit.sound in (TAPER, ROOM):
            nfade = min(round(.025 * sr), end_a, total-start_b, n//2)
            if nfade:
                fade = torch.linspace(0., 1., nfade)
                wave[..., end_a-nfade:end_a] *= 1-fade
                wave[..., end_a:end_a+nfade] *= fade
                wave[..., start_b-nfade:start_b] *= 1-fade
                wave[..., start_b:start_b+nfade] *= fade
    return {"waveform": wave, "sample_rate": sr}, message


def match_bridge_light(middle, first, last):
    """Match a generated exposure pulse to areas that agree in both source frames."""
    # Estimate channel shifts on a sparse grid so full-resolution joins stay cheap.
    a, b = first[::5, ::5], last[::5, ::5]
    steady = (a - b).abs().amax(-1) < .055
    if steady.float().mean() < .15:
        return middle
    t = torch.arange(1, len(middle)+1, dtype=middle.dtype)[:, None, None] / (len(middle)+1)
    reference = torch.lerp(a[steady][None], b[steady][None], t)
    delta = (middle[:, ::5, ::5][:, steady] - reference).median(dim=1).values
    if delta.mean(1).abs().max() < .045:
        return middle
    result = middle.clone()
    for frame, shift in zip(result, delta):
        # Preserve the whites of eyes and clothes where the exposure has clipped.
        weight = ((1. - frame.mean(-1, keepdim=True)) * 3.4 + .16).clamp_max(1.)
        frame.sub_(weight * shift).clamp_(0., 1.)
    return result


def merge_images(edit, bridge):
    a, b, n = edit.a, edit.b, edit.overlap
    if edit.mode == BRIDGE:
        if len(bridge) != edit.insert + 2:
            raise ValueError(f"过渡解码得到 {len(bridge)} 帧，请检查首尾帧节点的长度连接。")
        middle = fit(bridge[1:-1], (a.shape[2], a.shape[1]), CROP)
        middle = match_bridge_light(middle, a[-1], b[0])
        return torch.cat([a, middle, b])
    if edit.mode == CUT:
        return torch.cat([a[:len(a)-n], b])
    weights = torch.arange(1, n + 1, dtype=a.dtype).reshape(-1, 1, 1, 1) / (n + 1)
    blend = torch.lerp(a[-n:], b[:n], weights)
    return torch.cat([a[:-n], blend, b[n:]])


class AnimeJoinSetup(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="AnimeJoinSetup", display_name="10 · 接缝模式与预览", category="video/anime",
            description="左图是 A 的末帧，右图是 B 的首帧。仅 AI 模式运行 Wan。默认保留 A 的分辨率和帧率。",
            has_intermediate_output=True,
            inputs=[
                io.Video.Input("clip_a", display_name="视频 A"),
                io.Video.Input("clip_b", display_name="视频 B"),
                io.Combo.Input("rate", options=[FOLLOW, FPS16], display_name="输出帧率"),
                io.Combo.Input("framing", options=[PAD, CROP], display_name="对齐 B"),
                io.Boolean.Input("preview", default=False, display_name="只看预览", label_on="只看接缝", label_off="合成并保存"),
                io.DynamicCombo.Input("transition", display_name="衔接方式", options=[
                    io.DynamicCombo.Option(CUT, [
                        io.Boolean.Input("dedup", default=False, display_name="确认首尾重复",
                                         label_off="保留所有帧", label_on="去掉 1 帧"),
                    ]),
                    io.DynamicCombo.Option(FADE, [
                        io.Float.Input("seconds", default=.5, min=.05, max=10., step=.05, display_name="叠化秒数"),
                    ]),
                    io.DynamicCombo.Option(BRIDGE, [
                        io.Combo.Input("span", options=list(SPANS), default="标准 · 插 23 帧", display_name="过渡长度"),
                        io.Combo.Input("sound", options=[SILENCE, TAPER, ROOM], display_name="过渡声音"),
                        io.String.Input("motion", default="A single smooth movement connects the two poses. Keep the face, hands, lighting and background consistent.",
                                        display_name="过渡动作", multiline=True, dynamic_prompts=False),
                    ]),
                ]),
            ],
            outputs=[JoinType.Output(display_name="拼接方案"), io.Image.Output(display_name="A 末帧"),
                     io.Image.Output(display_name="B 首帧"), io.Int.Output(display_name="宽"),
                     io.Int.Output(display_name="高"), io.Int.Output(display_name="帧数"),
                     io.String.Output(display_name="过渡动作"), io.String.Output(display_name="接缝信息")],
        )

    @classmethod
    def execute(cls, clip_a, clip_b, rate, framing, preview, transition):
        a, b = clip_a.get_components(), clip_b.get_components()
        fps = Fraction(a.frame_rate) if rate == FOLLOW else Fraction(16)
        size = (a.images.shape[2], a.images.shape[1])
        notes = []
        first = align_clip(a, fps, size, framing, "A", notes)
        second = align_clip(b, fps, size, framing, "B", notes)
        mode = transition["transition"]
        insert = overlap = 0
        if mode == CUT:
            overlap = int(transition.get("dedup", False))
        elif mode == FADE:
            requested = max(1, round(transition["seconds"] * fps))
            overlap = min(len(first), len(second), requested)
        else:
            insert = SPANS[transition["span"]] - 2
        edit = Join(first, second, a.audio, b.audio, fps, mode, overlap, insert,
                    transition.get("sound", SILENCE), preview)
        shift = f"插入 {insert} 帧" if insert else (f"交叠 {overlap} 帧" if overlap else "不去重")
        if mode == CUT and overlap:
            shift = "已确认重复 · 去掉 1 帧"
        notes.append(f"{mode} · {shift} · {float(fps):g} fps")
        notes.append(f"B 从第 {edit.start} 帧（从 0 计）开始 · {float(edit.start / fps):.4f} 秒")
        notes.append(f"成片 {edit.count} 帧 · {float(edit.count / fps):.4f} 秒 · {size[0]} × {size[1]}")
        if preview:
            notes.append("预览中 · 关闭「只看预览」再保存。")
        wan_size = canvas(first)
        left = fit(first[-1:], wan_size)
        right = fit(second[:1], wan_size)
        return io.NodeOutput(edit, left, right, *wan_size, insert + 2, transition.get("motion", ""),
                             "\n".join(notes), ui=ui.PreviewImage(pair(left, right)))


class AnimeJoinFinish(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="AnimeJoinFinish", display_name="10 · 对齐音画与接缝", category="video/anime",
            inputs=[JoinType.Input("edit", display_name="拼接方案"),
                    io.Image.Input("bridge", lazy=True, optional=True, display_name="过渡片段")],
            outputs=[io.Image.Output(display_name="画面"), io.Audio.Output(display_name="声音"),
                     io.Float.Output(display_name="帧率"), io.String.Output(display_name="声音说明")],
        )

    @classmethod
    def check_lazy_status(cls, edit, bridge=None):
        return ["bridge"] if edit.mode == BRIDGE and not edit.preview and bridge is None else []

    @classmethod
    def execute(cls, edit, bridge=None):
        if edit.preview:
            return preview_only("仅查看接缝 · 没有运行采样或写入成品")
        images = merge_images(edit, bridge)
        audio, info = mix_audio(edit)
        return io.NodeOutput(images, audio, float(edit.fps), info)
