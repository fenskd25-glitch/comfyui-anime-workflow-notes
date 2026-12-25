from comfy_api.latest import ComfyExtension

from .shots import AnimeShotSetup, AnimeWanShot, AnimeShotFinish
from .stitch import AnimeJoinSetup, AnimeJoinFinish
from .lite import AnimeDubSetup, AnimeCutSetup


class AnimeVideo(ComfyExtension):
    async def get_node_list(self):
        return [AnimeShotSetup, AnimeWanShot, AnimeShotFinish,
                AnimeJoinSetup, AnimeJoinFinish, AnimeDubSetup, AnimeCutSetup]


async def comfy_entrypoint():
    return AnimeVideo()
