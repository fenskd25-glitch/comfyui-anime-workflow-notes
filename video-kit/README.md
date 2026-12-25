# Wan Video Kit · 08 图生视频与 10 双视频衔接

[下载视频工具包 ZIP](https://github.com/fenskd25-glitch/comfyui-anime-workflow-notes/releases/latest/download/wan-video-kit.zip) · [交给 AI 助手安装](AGENTS.md) · [模型清单与 SHA-256](models.json)

已有一张插画，可以用 08 生成第一个镜头，再从片尾续写。已有两段视频，可以直接打开 10。两种安装方式都保留 **配音、轻量对口型、直接拼接和淡入淡出**。

| 第一次选择 | 适合做什么 | 模型全缺时的下载量 |
| --- | --- | ---: |
| **1 · 完整版** | 包含下列轻量版功能，另有单图生成、首尾帧生成、视频续写、AI 自然过渡 | 约 18.25 GB |
| **2 · 轻量版** | 给现有视频配音、对口型、移除声音、直接拼接、去重复帧和叠化。无需 Wan 或 GGUF | 约 44.6 MB |

下载量仅计算模型。工具包不含权重、ComfyUI、视频或录音。使用你有权处理的素材。已装过轻量版也可以再装完整版，工作流名称不同。

## Windows 第一次安装

1. 先备好可以运行的 ComfyUI。没有安装时可看[官方便携版指南](https://docs.comfy.org/installation/comfyui_portable_windows)。
2. 下载 `wan-video-kit.zip`，**完整解压**。将包含 `ComfyUI` 和 `python_embeded` 的便携版根目录拖到 `Install-Windows.cmd` 上。也可以把解压出的 `Wan-Video-Kit` 文件夹放在这两个目录旁边，双击里面的启动脚本。
3. 核对窗口里的目录和 Python。第一次选版本，**1 完整版，2 轻量版**。查看缺少的文件、预计下载量和下方上游条款。第二次选安装方式，**1 补齐缺项，2 只复制工作流与节点**。在选择处按 Enter 可退出。若已经就绪，不再询问安装方式。
4. 安装完成后重启对应的 ComfyUI，刷新网页，从「工作流 → WanVideoKit」打开 08 或 10。轻量版名称带 Lite。也可以拖入解压目录里对应版本的 JSON。请先上传自己的素材，关闭「只看预览」才会保存到 `output/WanVideoKit`。

**非便携版或其他平台**　使用 ComfyUI 自己的 Python 按 [AGENTS.md](AGENTS.md) 中的命令安装。安装器不会启动或重启服务。文件名相同但内容不同会列出冲突，保留原文件。工作流默认安装在 `user/default/workflows/WanVideoKit`，其他用户目录可手动导入 JSON。

## 用 08 做一个有声音的镜头

| 任务 | 准备什么 | 会发生什么 |
| --- | --- | --- |
| 单图生成 | 首图 | 生成一段新视频。自动画幅跟随原图，补边保留全图 |
| 首尾帧生成 | 首图和尾图 | 按首图的工作尺寸对齐尾图，描述两端之间的动作 |
| 视频续写 | 原视频 | 取最后一帧生成下一段，输出中只含新片段。再用 10 接回原片 |
| 已有视频配音 | 原视频和配音 | 沿用原片画面尺寸、帧率和时长，替换原声。轻量版直接进入此任务 |

**先出画面**　完整版先选「单图生成」「无声」「约 3 秒」。上传首图，在黄色框写变化，例如 `A botanist looks up from the open book. The leaves sway gently by the window.` 镜头菜单可选固定、推进、拉远或跟随。开启「只看预览」检查构图，关掉后正式生成。新片段为 16 fps，三个时长预设分别为 49、65、77 帧。配音过长会提示分段，单次最多 4.8125 秒。

**再配音**　选择「已有视频配音」，上传原片和录音。「仅配音」替换音轨。「轻量对口型」还会在 CPU 上定位动漫人脸，按音量和频谱改变嘴部开合与宽度。「无声」会移除原声。反复调口型时可直接复用原片，跳过 Wan 采样。

**校准嘴位**　开启预览，确认首帧十字标记落在嘴唇上。向右、向下偏移用正数，单位为输出像素。可选 `shy_cute`、`cheerful`、`gentle`，支持大小与横纵偏移。关闭预览后看右侧实际定位帧数。以单个清晰动漫人脸为主，遮挡、多人、侧脸或快速转头时可能偏移。定位失败的帧保留原画。轻量口型不能保证逐音素准确。

## 用 10 接上下一段

把前一段放 A，后一段放 B。预览左侧是 A 末帧，右侧是 B 首帧。默认采用 A 的尺寸和帧率，B 自动对齐。B 的第一句对白时间等于面板中的 B 起点加上 B 自己的片头停顿。

| 接法 | 什么时候用 | 对时长和声音的影响 |
| --- | --- | --- |
| 直接拼接 | 同一动作或连续对白 | 默认保留全部帧。仅在两端重复时打开去掉 1 帧 |
| 淡入淡出 | 换场、时间跳转 | 画面和音轨同步交叠，时长减少相应秒数 |
| AI 自然过渡 | 同一场景有动作跳变，限完整版 | 用 Wan 补出中间动作，去掉两端后净插入 11、23 或 35 帧。声音可留白、短淡化或延续安静环境声 |

某一段没有声音时，10 会按该段时长补静音。拼第三段时把上次输出作为 A。长片会占用更多内存，建议先用短片试接。

## 文件来源与复用

安装器用固定版本下载，校验新文件的 SHA-256，模型支持断点续传。常规检查按路径和大小复用，`--verify` 可逐一核对已有文件。完整文件名、来源和散列见 [models.json](models.json)。请阅读各发布方的使用条件，尤其是模型和 LoRA 的许可。

| 用途 | 上游 | 相对 ComfyUI 的目录 |
| --- | --- | --- |
| 两个版本共用 | [动漫人脸检测 v1.4 S](https://huggingface.co/deepghs/anime_face_detection/tree/main/face_detect_v1.4_s) 的 `model.onnx` | `custom_nodes/ComfyUI-AnimeLipSync/models`，命名为 `anime_face_detect.onnx` |
| 高噪和低噪主模型 | [Wan 2.2 I2V A14B Q3_K_S](https://huggingface.co/QuantStack/Wan2.2-I2V-A14B-GGUF) | `models/unet`，也检查 `models/diffusion_models` |
| 文本编码 | [UMT5 XXL Q4_K_M](https://huggingface.co/city96/umt5-xxl-encoder-gguf) | `models/text_encoders`，也检查 `models/clip` |
| 视频解码 | [Wan 2.1 VAE](https://huggingface.co/Comfy-Org/Wan-2.2/tree/main/split_files/vae) | `models/vae` |
| 高低噪加速 | [Lightx2v 260412 rank 64 两份 LoRA](https://huggingface.co/Kijai/WanVideo_comfy/tree/main/LoRAs/Wan22_Lightx2v) | `models/loras` |
| GGUF 读取 | [city96/ComfyUI-GGUF 固定版本](https://github.com/city96/ComfyUI-GGUF/tree/6ea2651e7df66d7585f6ffee804b20e92fb38b8a) | `custom_nodes/ComfyUI-GGUF`，轻量版无需安装 |

完整安装会按需从 GitHub 获取 GGUF 节点，使用目标环境的 pip 补齐所需 Python 包，从 Hugging Face 下载所缺模型。两个版本都需要可用的 ComfyUI 视频与音频节点、PyAV、SciPy 和 ONNX Runtime。生成视频及 AI 过渡另需能运行 Wan 的设备，CPU 口型不代表整个工作流都适合 CPU 采样。

## 常见问题与分享

- **打开后缺节点**　检查是否装到了正在运行的那套 ComfyUI，重启后刷新。只有轻量版时请打开带 Lite 的两个文件。
- **没有新视频**　先看「只看预览」、配音长度和右侧提示。原片已有声音时重新配音会替换原声。
- **模型已在其他位置**　使用自定义模型目录时先核对文件名和散列，避免重复下载。自动检查覆盖上表路径，额外映射需要手动确认。
- **发给别人之前**　工具包不上传素材。ComfyUI 保存视频时可能嵌入工作流、提示词和输入文件名。对外分享可在启动 ComfyUI 时使用 `--disable-metadata` 后重新导出，再检查成片、音轨和文件属性。分享排错信息请去掉地址、账号、绝对路径和私人文件名。

**本版测试**　ComfyUI 0.44.0，四份画布均通过编辑器加载与节点检查。轻量版独立于 GGUF，试片对口型定位 77/77 帧。49 帧与 77 帧的两段 16 fps 视频，直接拼接输出 126 帧，叠化半秒输出 118 帧，实测 B 音轨起点误差均小于 0.001 帧。完整版另验了配音、去重复帧和各生成模式的预览。测试数字仅代表这组素材。

**English** · Extract the ZIP and drop a working ComfyUI portable folder onto `Install-Windows.cmd`. Choose 1 for the full Wan workflows or 2 for lightweight dubbing, lip sync, cuts and fades. Then choose 1 to install missing components or 2 for offline files only. Restart ComfyUI and open **Workflows → WanVideoKit**. See [AGENTS.md](AGENTS.md) for command-line setup.
