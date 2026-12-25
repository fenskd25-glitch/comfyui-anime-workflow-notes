"""Post-production controls for graphs that have no Wan sampling branch."""

from .common import AUTO, PAD
from .shots import DUB, AnimeShotSetup
from .stitch import BRIDGE, AnimeJoinSetup


class AnimeDubSetup(AnimeShotSetup):
    @classmethod
    def define_schema(cls):
        schema = super().define_schema()
        schema.node_id = "AnimeDubSetup"
        schema.display_name = "08 · 轻量配音与口型"
        schema.description = "选择原片和配音。无声模式移除原声。"
        schema.inputs = [x for x in schema.inputs if x.id in {"clip", "voice", "sound", "preview"}]
        return schema

    @classmethod
    def check_lazy_status(cls, sound, **values):
        return super().check_lazy_status(DUB, sound, **values)

    @classmethod
    def execute(cls, sound, preview, clip=None, voice=None):
        return super().execute(DUB, sound, AUTO, PAD, "", "固定", preview, clip=clip, voice=voice)


class AnimeCutSetup(AnimeJoinSetup):
    @classmethod
    def define_schema(cls):
        schema = super().define_schema()
        schema.node_id = "AnimeCutSetup"
        schema.display_name = "10 · 轻量拼接与叠化"
        schema.description = "直接拼接或淡入淡出。按 A 的画幅对齐 B。"
        transition = next(x for x in schema.inputs if x.id == "transition")
        transition.options = [option for option in transition.options if option.key != BRIDGE]
        return schema
