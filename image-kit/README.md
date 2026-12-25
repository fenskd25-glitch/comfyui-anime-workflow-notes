# Anima Image Kit · ComfyUI 生图工作流

用 06 从文字生成一张插画，再把它交给 09 画下一幕或更换人物。两个入口共用一组服装设置。需要一套能运行的 ComfyUI，建议先确认原有工作流能出图。

[下载完整工具包](https://github.com/fenskd25-glitch/comfyui-anime-workflow-notes/releases/latest/download/anima-image-kit.zip) · [给 AI 助手的安装步骤](AGENTS.md) · [模型清单和 SHA-256](models.json)

## Windows 便携版

1. 下载并**完整解压**，不要在压缩包内直接运行。把包含 `Install-Windows.cmd` 的文件夹放进 ComfyUI 便携版目录，与 `ComfyUI` 和 `python_embeded` 两个文件夹并列。也可以把便携版根目录拖到 `Install-Windows.cmd` 上。
2. 双击 `Install-Windows.cmd`，检查显示的目标目录、Python 和下载量。先阅读下方模型条款。选 **1** 补齐缺少的模型与 CPU 识别依赖，选 **2** 只复制工作流和节点。按 Enter 退出。已有同名文件不一致时，安装器会列出冲突，不覆盖。
3. 重启 ComfyUI，刷新网页，在「工作流 → AnimaKit」打开 06，直接点运行。也可把解压后 `workflows` 内的 JSON 拖进画布。只拖 JSON 之前，需要先装好配套节点和模型。
4. 生成后打开 09，在原图节点上传刚生成的图片，选择剧情延展或更换人物。输出保存在 ComfyUI 的 `output/AnimaKit` 目录。

还没有 ComfyUI 时，先按[官方便携版指南](https://docs.comfy.org/installation/comfyui_portable_windows)安装适合显卡的版本。工具包不含 Python、显卡驱动或 ComfyUI 主程序。

## 四个入口

| 在哪里选择 | 操作 | 预期结果 |
| --- | --- | --- |
| 06 · 关闭 2K 精修 | 修改人物、动作和场景。可沿用描述中的衣服，或用服装设计指定穿搭 | 标准图 1024 × 1536 |
| 06 · 开启 2K 精修 | 自动切换底图、质量词、负面词和二次采样 | 精修图 1344 × 2016 |
| 09 · 关闭更换人物 | 上传原图，设置和原图相同的宽高比例，改写黄色动作词 | 默认降噪 0.24，适合轻微变化。需要更大动作时可逐步调高 |
| 09 · 开启更换人物 | 输入新人物和发色。默认自动选择人物区域，尽量保留手势、视线、原衣和环境 | 按原图尺寸合成。多人、遮挡或轮廓不准时可切到手绘蒙版 |

**第一次用**　保留 06 的植物插画示例。把生成图送到 09 后，先用「只识别原衣」检查衣袖，再改成「保留原衣换人」运行。只识别时没有新图，预览里可能留着上一次结果。

**复用穿搭**　在 06 的服装节点点「保存这套穿搭」，在同一个浏览器和站点打开 09，选「更换人物」，再点「套用共用穿搭」。会带入最近保存的 16 项设置。左右按人物自己的方向判断。颜色受光照影响，袖口、图案和手指需看成图确认。

## 模型与运行环境

完整安装从下列发布页对应的固定版本下载，缺少全部文件时约 **6.39 GB**，另需运行空间。模型权重不在压缩包内。下载前请阅读各发布方的许可，尤其是 Anima 和 UltraSharp 的非商用条款。依赖或模型下载会连接相应发布服务。工作流的图片和提示词在本机处理，安装器没有遥测或上传素材的功能。

| 用途 | 上游与文件 | 放入 ComfyUI 的目录 |
| --- | --- | --- |
| 生成 | [Anima](https://huggingface.co/circlestone-labs/Anima) · `anima-aesthetic-v1.1.safetensors` | `models/diffusion_models` |
| 文本与解码 | 同一发布页 · `qwen_3_06b_base.safetensors`、`qwen_image_vae.safetensors` | 分别放入 `models/text_encoders`、`models/vae` |
| 2K 超分 | [UltraSharp](https://huggingface.co/Kim2091/UltraSharp) · `4x-UltraSharp.safetensors` | `models/upscale_models` |
| 自动蒙版 | [Anime Segmentation](https://huggingface.co/skytnt/anime-seg) · `isnetis.onnx` | `models/background_removal` |
| 肘腕与眼位 | [RTMPose](https://huggingface.co/Tau-J/RTMPose) · 下载归档，提取 `end2end.onnx` 并按清单重命名 | `models/detection` |
| 服装标签 | [WD14 SwinV2](https://huggingface.co/SmilingWolf/wd-swinv2-tagger-v3) · `model.onnx`、`selected_tags.csv` | `models/wd-swinv2-tagger-v3` |

发布版移除了额外 LoRA 依赖，重新编写了示例提示词。两个工作流都会自动选择对应的固定负面词。识别使用 ONNX Runtime 的 CPU 后端，出图使用 ComfyUI 原有的推理设备。服装标签依赖本包目录约定，不需要额外的识别服务。

## 已有 Python 环境或手动安装

在解压目录打开终端，用 **ComfyUI 自己的 Python** 运行。将 `COMFY_ROOT` 换成含 `custom_nodes` 的实际目录。

```sh
python install.py --comfy "COMFY_ROOT" --check --json
python install.py --comfy "COMFY_ROOT" --install --deps --download
python install.py --comfy "COMFY_ROOT" --check --verify --json
```

- `--check` 只检查。默认用文件大小判断已有模型，`--verify` 会逐个比对 SHA-256。新下载的文件始终校验。网络中断后可重复同一安装命令，支持继续下载。
- `--install` 单独使用只复制文件。`--deps` 仅在缺少 ONNX Runtime 时通过 pip 补装。`--download` 才会下载缺少的模型。安装器不改动其他节点或已有工作流。
- 手动安装时将 `custom_nodes` 下的两项复制进对应目录，完整保留 `web` 子目录。使用 ComfyUI 的 Python 安装缺少的 `onnxruntime`。模型按表放置，然后重启，拖入工作流。
- 使用其他模型目录时请对照 [models.json](models.json) 手动核对。安装器只检查目标目录的标准布局，不会扫描整台电脑。节点和模型均安装完成后，可以运行 `python install.py --comfy "COMFY_ROOT" --check --probe 8188 --json`，端口按实际设置替换。

## 遇到问题

| 现象 | 优先检查 |
| --- | --- |
| 工作流显示缺失节点 | 确认装在正在使用的 ComfyUI 目录，查看启动日志有无导入失败。补齐依赖后重启并刷新页面 |
| 缺少 ComfySwitchNode 或 V3 接口 | 对照实测环境 ComfyUI 0.44.0，使用支持相应内置节点和 V3 API 的版本 |
| 模型不在列表，或提示校验失败 | 核对模型文件名、位置与清单。已有文件存在差异时先保留原件，手工确认版本 |
| 2K 内存或显存不足 | 先关闭 2K 精修跑通标准档，再按本机情况调整 |
| 09 换人没出图 | 确认上传了原图，已切换到更换人物，服装模式未停留在「只识别原衣」 |

提交问题时只需提供版本、缺失节点名称和脱敏后的报错摘要。请先检查截图、工作流和 PNG 元数据中是否有个人信息。

## English quick start

Extract the whole release. Use an existing ComfyUI installation. On Windows Portable, drag the portable root folder onto `Install-Windows.cmd`. Read the linked model terms before choosing full setup. Option 2 copies the files offline. Restart ComfyUI and open **AnimaKit → 06**. For 09, supply your own image. The mode switch selects story editing or character replacement. See [the agent guide](AGENTS.md) for non-interactive setup and exit codes.
