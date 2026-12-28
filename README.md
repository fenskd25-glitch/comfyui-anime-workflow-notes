# ActionPose 与 ComfyUI 动漫生图、视频工作流

**[下载 ActionPose 工作台 ZIP](https://github.com/fenskd25-glitch/comfyui-anime-workflow-notes/releases/latest/download/actionpose-comfyui-kit.zip)**　·　[安装与使用](actionpose-kit/README.md)　·　[交给 AI 助手配置](actionpose-kit/AGENTS.md)

想从参考图识别动作、改词、调用 ComfyUI 并排看成图，下载 **ActionPose 工作台**。包内已有 06 和 09 的工作流、服装节点和人像蒙版节点。只在 ComfyUI 里搭图，选下方图片包或视频包即可。

**[下载 Wan 视频工具包 ZIP](https://github.com/fenskd25-glitch/comfyui-anime-workflow-notes/releases/latest/download/wan-video-kit.zip)**　·　[视频安装与操作](video-kit/README.md)　·　[AI 助手安装视频包](video-kit/AGENTS.md)

**[下载 Anima 生图工具包 ZIP](https://github.com/fenskd25-glitch/comfyui-anime-workflow-notes/releases/latest/download/anima-image-kit.zip)**　·　[安装说明](image-kit/README.md)　·　[AI 助手安装指南](image-kit/AGENTS.md)　·　[版本记录](https://github.com/fenskd25-glitch/comfyui-anime-workflow-notes/releases)

| 入口 | 能做什么 |
| --- | --- |
| **06 文生图** | 标准和 2K 精修一键切换，共用人物、动作和穿搭设置 |
| **08 图生视频** | 单图、首尾帧、续写、已有视频配音。轻量对口型保留三种风格、嘴位预览与偏移微调 |
| **09 图生图** | 剧情延展或更换人物，支持人物自动蒙版、原衣识别、保留衣服、改色、分别指定两侧袖长 |
| **10 双视频衔接** | 直接拼接、去重复帧、淡入淡出、AI 自然过渡，按帧率对齐声音 |

## 安装 ActionPose 工作台

**自己安装**　完整解压，将 Windows 便携版 ComfyUI 的根目录拖到 `Install-Windows.cmd` 上。核对目标、模型条款和缺项后选 1。若已运行的 ComfyUI 刚装了新节点，请先重启它。双击 `Start-ActionPose.cmd`，选择图片，点「识别并生图」。已有图片包可复用模型。首次全装模型约 6.48 GB，单独识别约 613 MB。

**复制给 AI 助手**

> 请从 https://github.com/fenskd25-glitch/comfyui-anime-workflow-notes/releases/latest 下载 actionpose-comfyui-kit.zip，核对发布页 SHA-256，按包根目录的 AGENTS.md 为我的本机 ComfyUI 配置 ActionPose。先检查已有环境和可复用模型，列出缺项与下载量。在我同意后补齐缺项并启动本机服务。保留现有工作流、模板和启动参数，不开放外网端口。验证 CPU 识别、06 和 09 节点、服装选项及并排回图。没有实际生成的项目请注明，别把图片、个人路径或日志发到外部。

**English** · [ActionPose](actionpose-kit/README.md) recognizes poses locally on CPU and sends editable prompts to the bundled 06/09 image workflows on your own ComfyUI instance. It also prepares Wan and SDXL prompts for copying. Open the [assistant guide](actionpose-kit/AGENTS.md) for CLI setup.

## 安装 08 和 10

**自己安装**　完整解压视频包，将 Windows 便携版 ComfyUI 文件夹拖到 `Install-Windows.cmd`。第一次选 **1 完整版** 或 **2 轻量版**，第二次选 **1 补齐缺项** 或 **2 仅复制文件**。阅读上游条款后再下载。重启后打开「工作流 → WanVideoKit」。

已有视频只需配音、对口型、直接拼接或叠化，选轻量版即可，缺少人脸模型时下载约 **44.6 MB**。从图片生成、续写或 AI 过渡选完整版，模型全缺约 **18.25 GB**。两个版本共用口型节点。

**复制给 AI 助手**

> 请从 https://github.com/fenskd25-glitch/comfyui-anime-workflow-notes/releases/latest 下载 wan-video-kit.zip，核对发布页 SHA-256，按包内 AGENTS.md 给现有 ComfyUI 安装 08 和 10。先检查已有模型和依赖，说明完整版与轻量版各缺多少。保留轻量对口型，不覆盖原文件。下载模型、安装依赖、重启前先征得我的同意。最后分别说明安装、节点检查和实际出片的结果。

**English** · [Download the video kit](https://github.com/fenskd25-glitch/comfyui-anime-workflow-notes/releases/latest/download/wan-video-kit.zip) for Wan image-to-video, continuation, dubbing, lip sync and transitions. Lite handles existing clips without Wan weights.

## 安装 06 和 09

**自己安装**　已有 Windows 便携版 ComfyUI 时，完整解压，把便携版文件夹拖到 `Install-Windows.cmd` 上。阅读模型许可后选 1 补齐缺项，或选 2 只复制文件。重启后在工作流列表打开 `AnimaKit → 06`。模型不随包分发，全部缺少时需另下载约 6.39 GB。

**让 AI 助手安装**　复制下面一句给能操作本机文件的助手。

> 请从 https://github.com/fenskd25-glitch/comfyui-anime-workflow-notes/releases/latest 下载 anima-image-kit.zip，核对发布页 SHA-256，按包内 AGENTS.md 为我现有的 ComfyUI 安装 06 和 09。先检查并复用已有模型，报告缺项和下载量。未经我同意不要下载模型、安装依赖或重启，不要覆盖已有文件。安装后核对节点和工作流，区分已安装与已实际出图。

**English** · Download the ZIP above for two ready-to-import ComfyUI workflows, their custom nodes, a portable Windows launcher and a Python installer. Read the [setup guide](image-kit/README.md) before downloading model weights.

## 实测笔记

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
- **公开内容**　[ActionPose 工作台](actionpose-kit)、[图片包](image-kit) 与[视频包](video-kit) 使用公开示例。仓库不含个人素材、成品、模型权重或运行日志。

欢迎在 [Issues](https://github.com/fenskd25-glitch/comfyui-anime-workflow-notes/issues) 里贴复现条件。提供裁切情况、关键标签分数、蒙版范围或输入输出帧率，通常就足以开始定位。请只分享自己有权公开的素材。

## 示例许可

[MIT 许可](examples/LICENSE) 适用于本仓库 `examples/` 下专为教学编写的三个 Python 示例。文中引用的模型、项目和工作流各自遵循其原有许可。
