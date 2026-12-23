# ComfyUI 动漫工作流实测笔记

一张伏案写字的插画，经姿势识别再送进图生图，变成了坐在床上抱膝看镜头。我们沿着提示词、重绘蒙版和合成结果逐步排查，最后又在手腕上发现一小截没换色的旧袖口。

这份笔记把每一步能测的东西单独列出来。读者可以用自己的图片、标签分数和视频帧数复查。文中给出了具体参数，也标出了哪些结论只适用于这一张图。

**English summary** · Field notes on anime pose prompts, WD14 prop tags, mask-based character replacement in ComfyUI and Wan clip timing. Three small Python examples run locally. The latest tests cover per-arm sleeve changes, decoded audio alignment across seven joins, exposure correction on a generated bridge, and a side-profile lip-sync comparison.

**2026-12-23 更新**　同一张写字图做了五次换人或换装对照。换短袖时，台灯照亮的纸面一度被画进了前臂。视频里还遇到另一处亮度问题，两个端点的光线一致，生成的过渡却突然闪白。两处问题的检查方法和实测结果都记录在下面。

## 遇到同样的问题，从这里开始

| 现象 | 先检查什么 | 可用材料 |
| --- | --- | --- |
| 写字变抱膝，侧脸变正脸 | 腿的落点、空手词、默认场景，还有头和眼睛的区别 | [写字图的分数与提示词对照](docs/pose.md) · [补词示例](examples/props.py) |
| 换人之后视线漂移，旧发色和袖口留下来 | 把加噪、合成、局部跟色的范围分别预览 | [换人和袖口修正](docs/masks.md) · [区域差异检查](examples/check_edit.py) |
| 一只手按纸、一只手握笔，只想改其中一侧袖长 | 先分清人物左右，再分别检查两侧袖口和前臂 | [分臂判断与五组对照](docs/masks.md#怎样分开判断左右袖长) |
| 标准和高清模式里出现两份负面词 | 切换时检查实际接入编码器的那一份 | [模式切换的接法](docs/masks.md#把模式开关接完整) |
| 两段视频拼好，第二段台词却晚了 | 输出帧率、重复端点、缺失的音轨 | [视频接缝时间表](docs/video.md) · [时间计算示例](examples/timing.py) |
| AI 过渡突然闪白，或声音对齐但嘴没动 | 分开检查静止区域亮度、音轨位置和嘴部动作 | [过渡亮度与口型对照](docs/video.md#怎样检查过渡闪白) |

## 先跑两个无需模型的例子

在仓库根目录用 Python 3 运行。前两个脚本只用标准库。

```sh
python examples/props.py
python examples/timing.py
```

第一个例子给出 `holding a pen and writing at a desk`。如果输入只有 `pen`，输出也只有 `pen`。第二个例子给出两段 77 帧视频直接拼接、插入过渡、交叠淡化时 B 段的准确起点。

第三个脚本需要 Pillow。准备两张同尺寸 PNG 和一张灰度蒙版，**白色允许变化，黑色保护**。脚本只读取本机文件。

```sh
python examples/check_edit.py before.png after.png allowed.png
```

## 证据范围

- **做过实测**　单张写字图的 CPU 标签分数、姿态描述、Anima 换人和袖口修正。姿势回归包括 5 张测试图和 7 个旧样例，含预期拒识与部分识别。
- **检查过成片**　[七组音画衔接](docs/video.md#从成片反查第二段的起点)覆盖直接拼接、去重、叠化、AI 过渡、混合帧率和无声片段。另有一次低头侧脸的轻量口型与原生 S2V 对照。
- **结论边界**　同一构图的五组局部像素数据不能推算其他场景的成功率。声音相关系数只能帮助定位音轨，嘴型需要逐帧看。
- **公开内容**　经验、必要的参数和独立教学示例。示例无需原项目，仓库不含原图、生成成品、权重或可直接导入的完整工作流。

欢迎在 [Issues](https://github.com/fenskd25-glitch/comfyui-anime-workflow-notes/issues) 里贴复现条件。提供裁切情况、关键标签分数、蒙版范围或输入输出帧率，通常就足以开始定位。请只分享自己有权公开的素材。

## 示例许可

[MIT 许可](examples/LICENSE) 适用于本仓库 `examples/` 下专为教学编写的三个 Python 示例。文中引用的模型、项目和工作流各自遵循其原有许可。
