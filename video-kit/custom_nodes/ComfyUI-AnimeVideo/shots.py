"""08 · Plan one Wan shot, or dub existing frames without loading a diffusion model."""

from dataclasses import dataclass
import math
import re

import torch

import nodes
from comfy_api.latest import io, ui
from comfy_extras.nodes_wan import WanFirstLastFrameToVideo, WanImageToVideo

from .common import AUTO, CROP, PAD, SIZE, audio_span, canvas, duration, fit, pair, preview_only


SINGLE, ENDS, CONTINUE, DUB = "单图生成", "首尾帧生成", "视频续写", "已有视频配音"
MUTE, VOICE, LIPS = "无声", "仅配音", "轻量对口型"
FPS = 16
FOLLOW = "跟随配音"
LENGTH = {"约 3 秒": 49, "约 4 秒": 65, "约 4.8 秒": 77}
CAMERA = {
    "固定": "Locked steady tripod camera.",
    "推进": "The camera slowly pushes in toward the subject.",
    "拉远": "The camera slowly pulls back from the subject.",
    "跟随": "The camera smoothly tracks the subject's movement.",
}
CAMERA_CUE = re.compile(
    r"(?ix)(?:^|(?<=[.,;:，。；]))\s*(?:"
    r"(?:(?:locked|static|fixed|steady|stationary|tripod|still)\s+)+(?:shot|camera)(?:\s+(?:angle|position))?"
    r"|(?:the\s+)?camera\s+(?:(?:stays|remains|is)\s+(?:still|fixed|static|steady|locked)"
    r"|(?:slowly\s+|smoothly\s+|gently\s+)?(?:pushes\s+in|pulls\s+(?:out|back)|zooms\s+(?:in|out)|follows|tracks)\b[^,.;:，。；]*)"
    r"|(?:slow\s+|smooth\s+)?(?:zoom[ -](?:in|out)|push[ -]in|pull[ -]back|tracking\s+shot)"
    r"|固定镜头|镜头(?:缓慢|平稳)?(?:固定|推进|拉远|跟随))\s*(?:[,.;:，。；]\s*|$)"
)
ShotType = io.Custom("ANIME_SHOT")


def action_text(camera, style, action):
    parts = [CAMERA[camera]]
    for text in (style, action):
        value = CAMERA_CUE.sub(" ", text).strip(" ,.;:，。；\n")
        if value:
            parts.append(value + ("" if value.endswith(("!", "?", "！", "？")) else "."))
    return " ".join(parts)


def length_for(preset, audio):
    # A 77-frame soundtrack at 22050 Hz ends between two samples.
    frames = round(duration(audio) * FPS)
    if audio and audio["waveform"].shape[-1] > round(frames * audio["sample_rate"] / FPS):
        frames += 1
    needed = max(5, 1 + 4 * math.ceil((frames - 1) / 4))
    return max(LENGTH.get(preset, 0), needed)


def last_picture(video):
    # Decode only the tail of a file, then own one frame rather than keeping the batch.
    start = max(0.0, video.get_duration() - max(0.5, 2.0 / float(video.get_frame_rate())))
    tail = video.as_trimmed(start_time=start, duration=0, strict_duration=False)
    return (tail or video).get_components().images[-1:].clone()


@dataclass
class Shot:
    first: torch.Tensor
    last: torch.Tensor | None
    length: int
    fps: float
    sound: str
    audio: dict | None
    existing: torch.Tensor | None
    preview: bool
    message: str


class AnimeShotSetup(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="AnimeShotSetup", display_name="08 · 镜头设置与构图", category="video/anime",
            has_intermediate_output=True,
            description="单图用首图，首尾帧增加尾图。续写只取原片末帧。已有视频配音沿用原片画幅、帧率与时长。",
            inputs=[
                io.Combo.Input("mode", options=[SINGLE, ENDS, CONTINUE, DUB], display_name="任务"),
                io.Combo.Input("sound", options=[MUTE, VOICE, LIPS], display_name="声音", default=MUTE),
                io.Combo.Input("layout", options=[AUTO, *SIZE], display_name="画幅"),
                io.Combo.Input("framing", options=[PAD, CROP], display_name="比例不同时"),
                io.Combo.Input("preset", options=[*LENGTH, FOLLOW], default="约 4.8 秒", display_name="时长"),
                io.Combo.Input("camera", options=list(CAMERA), display_name="镜头"),
                io.Boolean.Input("preview", default=False, display_name="只看预览", label_on="预览 · 不采样", label_off="生成并保存"),
                io.Image.Input("start", optional=True, lazy=True, display_name="首图"),
                io.Image.Input("end", optional=True, lazy=True, display_name="尾图"),
                io.Video.Input("clip", optional=True, lazy=True, display_name="原视频"),
                io.Audio.Input("voice", optional=True, lazy=True, display_name="配音"),
                io.String.Input("motion", force_input=True, optional=True, display_name="动作"),
                io.String.Input("style", force_input=True, optional=True, display_name="画风"),
            ],
            outputs=[ShotType.Output(display_name="镜头"), io.String.Output(display_name="正向词"),
                     io.String.Output(display_name="本次设置")],
        )

    @classmethod
    def check_lazy_status(cls, mode, sound, **values):
        needed = ["clip"] if mode in (CONTINUE, DUB) else ["start"]
        if mode == ENDS:
            needed.append("end")
        if sound != MUTE:
            needed.append("voice")
        return [name for name in needed if values.get(name) is None]

    @classmethod
    def execute(cls, mode, sound, layout, framing, preset, camera, preview, start=None, end=None,
                clip=None, voice=None, motion="", style=""):
        audio = None if sound == MUTE else voice
        if sound != MUTE and audio is None:
            raise ValueError("请选择配音文件，或将声音设为「无声」。")
        if mode in (DUB, CONTINUE) and clip is None:
            raise ValueError("请在原视频框选择上一段或要配音的视频。")
        if mode in (SINGLE, ENDS) and start is None:
            raise ValueError("请在首图框选择图片。")
        if mode == ENDS and end is None:
            raise ValueError("首尾帧生成还需要一张尾图。")
        seconds = duration(audio)
        frames = last = None
        notice = ""
        if mode == DUB:
            original = clip.get_components()
            frames = original.images[..., :3]
            fps = float(original.frame_rate)
            n = len(frames)
            first, last = frames[:1], frames[-1:]
            if seconds > n / fps + .001:
                notice = f"配音比原片长 {seconds - n / fps:.2f} 秒，请分段或延长原片。"
            config = "保留原画幅 · 跳过 Wan · 替换原音轨" if audio else "保留原画幅 · 跳过 Wan · 移除音轨"
        else:
            source = last_picture(clip) if mode == CONTINUE else start[:1]
            size = canvas(source, layout)
            first = fit(source, size, framing)
            if mode == ENDS:
                last = fit(end[-1:], size, framing)
            fps = FPS
            n = length_for(preset, audio)
            if preset == FOLLOW and audio is None:
                notice = "跟随配音需要声音，请选「仅配音」或「轻量对口型」，也可以改用固定时长。"
            elif n > 77:
                notice = f"配音 {seconds:.3f} 秒，超过单镜头 77 帧（4.8125 秒）。请把台词分段，末句未截断。"
            config = f"{camera}镜头 · {framing}"
            if preset in LENGTH and n > LENGTH[preset] and not notice:
                config += " · 已按配音加长"
        h, w = first.shape[1:3]
        summary = f"{mode}   {w} × {h}   {fps:g} fps\n{n} 帧 · {n/fps:.4f} 秒   {sound}"
        if audio:
            summary += f" {seconds:.3f} 秒"
        summary += "\n" + config
        if notice:
            summary += "\n请调整 · " + notice
        elif preview:
            summary += "\n预览中 · 关闭「只看预览」即可出片。"
        shot = Shot(first, last, n, fps, sound, audio, frames, preview or bool(notice), summary)
        positive = action_text(camera, style or "", motion or "") if mode != DUB else ""
        return io.NodeOutput(shot, positive, summary, ui=ui.PreviewImage(pair(first, last)))


class AnimeWanShot(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="AnimeWanShot", display_name="08 · Wan 单图 / 首尾帧", category="video/anime",
            inputs=[ShotType.Input("shot"), io.Conditioning.Input("positive"),
                    io.Conditioning.Input("negative"), io.Vae.Input("vae")],
            outputs=[io.Conditioning.Output(display_name="正向"), io.Conditioning.Output(display_name="负向"),
                     io.Latent.Output(display_name="潜空间")],
        )

    @classmethod
    def execute(cls, shot, positive, negative, vae):
        h, w = shot.first.shape[1:3]
        args = dict(positive=positive, negative=negative, vae=vae, width=w, height=h,
                    length=shot.length, batch_size=1, start_image=shot.first)
        if shot.last is not None:
            return WanFirstLastFrameToVideo.execute(**args, end_image=shot.last)
        return WanImageToVideo.execute(**args)


class AnimeShotFinish(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="AnimeShotFinish", display_name="08 · 声音与口型", category="video/anime",
            description="仅轻量对口型使用下方参数。向右、向下为正，单位为输出画面像素。预览时十字标出嘴位。",
            has_intermediate_output=True,
            inputs=[
                ShotType.Input("shot", display_name="镜头"),
                io.Image.Input("generated", lazy=True, optional=True, display_name="新画面"),
                io.Combo.Input("mouth_style", options=["shy_cute", "cheerful", "gentle"], display_name="嘴型风格"),
                io.Float.Input("mouth_size", default=1., min=.6, max=1.5, step=.05, display_name="大小"),
                io.Float.Input("mouth_x_offset", default=0., min=-40., max=40., step=.5, display_name="左右偏移"),
                io.Float.Input("mouth_y_offset", default=0., min=-20., max=20., step=.5, display_name="上下偏移"),
            ],
            outputs=[io.Image.Output(display_name="画面"), io.Audio.Output(display_name="声音"),
                     io.Float.Output(display_name="帧率"), io.String.Output(display_name="处理说明")],
        )

    @classmethod
    def check_lazy_status(cls, shot, generated=None, **kwargs):
        if shot.existing is None and not shot.preview and generated is None:
            return ["generated"]
        return []

    @classmethod
    def execute(cls, shot, mouth_style, mouth_size, mouth_x_offset, mouth_y_offset, generated=None):
        lip = nodes.NODE_CLASS_MAPPINGS["AnimeAudioLipSync"]() if shot.sound == LIPS else None
        if shot.preview:
            result = preview_only("仅预览 · 本次没有生成视频")
            if lip:
                view, note = lip.preview_position(shot.first, mouth_x_offset, mouth_y_offset)
                result = preview_only(note)
                result.ui = ui.PreviewImage(view)
            return result
        images = shot.existing if shot.existing is not None else generated
        fps = shot.fps
        sound = shot.audio
        note = "无声 · 没有加入音轨"
        if sound is not None:
            sr = sound["sample_rate"]
            sound = {"sample_rate": sr, "waveform": audio_span(sound["waveform"], round(len(images) * sr / fps))}
            note = "仅配音 · 画面未做口型处理"
        if lip:
            images, note = lip.animate(images, sound, fps, mouth_style, mouth_size, mouth_x_offset, mouth_y_offset)
        return io.NodeOutput(images, sound, fps, note)
