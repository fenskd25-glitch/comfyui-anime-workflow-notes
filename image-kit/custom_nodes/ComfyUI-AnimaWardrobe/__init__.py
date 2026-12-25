"""Shared 06 / 09 wardrobe controls, with optional reference analysis on the CPU."""
from dataclasses import dataclass

import torch
from comfy_api.latest import io, ComfyExtension
from comfy_execution.graph_utils import ExecutionBlocker

from . import design as d
from .recognize import arm_evidence, garment_names, tag_photo
from .regions import prepare, finish_layer

WEB_DIRECTORY = "./web"
Reference = io.Custom("ANIMA_WEAR_REFERENCE")
Cuffs = io.Custom("ANIMA_CUFFS")
Plan = io.Custom("ANIMA_WEAR_PLAN")


def controls(modes):
    return [
        io.Combo.Input("mode", options=modes, display_name="服装处理"),
        *(io.Combo.Input(name, options=list(values), display_name=label) for name,label,values in d.FIELDS),
        io.String.Input("detail", display_name="补充款式 / 图案", default="", dynamic_prompts=False),
    ]


def note(text):
    return {"text": [text]}


class AnimaWardrobe06(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="AnimaWardrobe06", display_name="06 · 服装设计", category="image/anima",
            description="标准和 2K 共用一套设计。左右按人物自身计算。不指定的部分沿用原提示。",
            has_intermediate_output=True,
            inputs=[io.String.Input("prompt", force_input=True, display_name="原正向词"),
                    *controls([d.DEFAULT, d.DESIGN])],
            outputs=[io.String.Output(display_name="穿搭正向词")],
        )

    @classmethod
    def execute(cls, prompt, mode, **options):
        if mode == d.DEFAULT:
            return io.NodeOutput(prompt, ui=note("沿用原提示词。选择「指定穿搭」后使用下方设计。"))
        text, outfit = d.compose(prompt, options)
        return io.NodeOutput(text, ui=note("本次服装 · " + outfit))


@dataclass
class Fit:
    preview: bool
    layers: list


class AnimaWardrobe09(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="AnimaWardrobe09", display_name="09 · 识别原衣与服装设计", category="image/anima",
            description="换人物专用。只识别原衣时跳过采样。改色只使用上身、内搭、袖子与下装的配色。",
            has_intermediate_output=True,
            inputs=[
                io.String.Input("prompt", force_input=True, display_name="角色提示"),
                io.Image.Input("original", display_name="原图"),
                io.Image.Input("base", display_name="换人底图"),
                io.Mask.Input("person", display_name="人物范围"),
                io.Mask.Input("redraw", display_name="重绘范围"),
                Reference.Input("reference", display_name="手臂与袖口"),
                *controls([d.DEFAULT, d.SCAN, d.KEEP, d.TINT, d.DESIGN]),
            ],
            outputs=[io.String.Output(display_name="人物和穿搭"), io.Image.Output(display_name="设计底图"),
                     io.Mask.Output(display_name="设计范围"), Cuffs.Output(display_name="保留袖口"),
                     Plan.Output(display_name="穿搭方案")],
        )

    @classmethod
    def execute(cls, prompt, original, base, person, redraw, reference, mode, **options):
        text, details = (d.compose(prompt, options) if mode == d.DESIGN else (prompt, ""))
        profiles = tuple(tuple(c for c in pair if c is not None) for _,pair,_ in reference)
        if mode == d.DEFAULT:
            return io.NodeOutput(text, base, redraw, profiles, Fit(False, []),
                                 ui=note("沿用原提示词与袖口处理。选「只识别原衣」可先看袖长、款式和取色。"))
        scan = mode == d.SCAN
        if not reference:
            return io.NodeOutput(text, base, redraw, profiles, Fit(scan, []),
                                 ui=note("当前是手绘蒙版。按手绘范围处理。需要自动识别衣袖时请选「自动识别 · 保留手势」。"))
        bases, weights, cuffs, layers, lines = [], [], [], [], []
        for i, (joints, pair, hair) in enumerate(reference):
            raw = original[i, ..., :3].cpu().float().numpy()
            tags = tag_photo(raw)
            evidence = [arm_evidence(raw, joints[[5+k,7+k,9+k]], pair[k], tags) for k in range(2)]
            lines.extend(["原图候选 · " + garment_names(tags), "人物左臂 · " + evidence[0][1],
                          "人物右臂 · " + evidence[1][1]])
            if scan:
                lines.append("只识别，本次没有生图。色号为当前光线下的衣料采样。")
                continue
            guide, mask, correction, label = prepare(
                raw, base[i].cpu().float().numpy(), person[i].cpu().float().numpy(),
                redraw[i].cpu().float().numpy(), joints, pair, evidence, options, mode, hair)
            bases.append(torch.from_numpy(guide).float())
            weights.append(torch.from_numpy(mask).float())
            layers.append(correction)
            keep = d.lengths(options) if mode == d.DESIGN else (d.SKIP,d.SKIP)
            cuffs.append(tuple(c for k,c in enumerate(pair) if c is not None and keep[k] in (d.LONG,d.SKIP)))
            lines.append(label)
        if details:
            lines.append("本次设计 · " + details)
        return io.NodeOutput(text, base if scan else torch.stack(bases),
                             redraw if scan else torch.stack(weights), tuple(cuffs), Fit(scan, layers),
                             ui=note("\n".join(lines)))


class AnimaWardrobeFinish(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="AnimaWardrobeFinish", display_name="09 · 服装保留与颜色合成", category="image/anima",
            inputs=[Plan.Input("plan", display_name="穿搭方案"),
                    io.Image.Input("result", lazy=True, display_name="换人图像")],
            outputs=[io.Image.Output(display_name="成品")],
        )

    @classmethod
    def check_lazy_status(cls, plan, result=None):
        return ["result"] if not plan.preview and result is None else []

    @classmethod
    def execute(cls, plan, result=None):
        if plan.preview:
            return io.NodeOutput(ExecutionBlocker(None))
        if not any(plan.layers):
            return io.NodeOutput(result)
        output = result.to(device="cpu", dtype=torch.float32, copy=True)
        for image, layer in zip(output, plan.layers):
            if layer is not None:
                finish_layer(image.numpy(), layer)
        return io.NodeOutput(output.to(result))


class WardrobeExtension(ComfyExtension):
    async def get_node_list(self):
        return [AnimaWardrobe06, AnimaWardrobe09, AnimaWardrobeFinish]


async def comfy_entrypoint():
    return WardrobeExtension()
