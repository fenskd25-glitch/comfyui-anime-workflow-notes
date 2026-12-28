# ActionPose · 从参考图到生成图

[下载 ActionPose 完整工具包](https://github.com/fenskd25-glitch/comfyui-anime-workflow-notes/releases/latest/download/actionpose-comfyui-kit.zip) · [给 AI 助手的安装步骤](AGENTS.md) · [识别模型与校验值](models.json)

选择一张图，点 **识别并生图**。左边看原图，右边看本机 ComfyUI 返回的成图。想先改动作、服装或道具，可点 **只识别**，编辑后再点 **用当前提示词生图**。

ZIP 已含 06、09 的公开工作流、人物蒙版、共用服装节点和安装程序。请用自己的素材。包里没有图片、录音、视频、个人设置、模型权重或 ComfyUI 主程序。

## 选哪种安装方式

| 要做的事 | 需要准备 | 模型下载量 |
| --- | --- | ---: |
| 接入已有 ComfyUI，第一次安装全部模型 | 可以正常运行的本机 ComfyUI | 约 6.48 GB |
| 之前已完整安装同仓库的 06、09 图片包 | 同一套 ComfyUI | 约 94.2 MB |
| 只识别图片、视频和复制提示词 | 64 位 Python 和 pip，无需 ComfyUI | 约 613 MB |

下载量按清单中的归档和文件大小计算，另需 Python 包、解压和运行空间。识别使用 CPU。生图资源由 ComfyUI 和所选模型决定。推荐 Python 3.11 至 3.13，实际测试使用 3.13。

## Windows 便携版

1. **完整解压** `actionpose-comfyui-kit.zip`，把解压后的 ActionPose 文件夹留在可写的位置。请保留里面的 `image-kit` 子目录。
2. 把包含 `ComfyUI` 和 `python_embeded` 的便携版根目录拖到 **Install-Windows.cmd** 上。也可以将 ActionPose 文件夹放到这两个目录旁边，双击安装脚本。
3. 核对目标目录、Python、缺项和下方模型条款。选 **1** 补齐依赖、模型、节点和工作流，选 **2** 只配置本地文件。缺少模型或依赖时离线配置会列出待补项。选择处按 Enter 取消。已有同名文件不同会提示冲突，保留原文件。
4. 若 ComfyUI 已运行并刚装过新节点，等队列空闲后按原来的方式重启它。双击 **Start-ActionPose.cmd**。浏览器打开后，先选一张单人、关节清楚的图片。
5. 先试「09 图生图 · 剧情延展」和「贴近原图」，点 **识别并生图**。首次加载模型需要一些时间。完成后可对照两张图、查看这次发送的词、下载 PNG 或修改黄框再生成。

**只做识别**　双击安装脚本，在目录输入处键入 `S`。若已自动找到便携版，使用命令 `python install.py --standalone --wizard`。完成后仍用同一个启动脚本。

**源码安装、非默认端口或其他平台**　按 [AGENTS.md](AGENTS.md) 指定解释器和端口。默认浏览器入口为 [本机 ActionPose](http://localhost:8765/)，ComfyUI 默认端口为 8188。未启动 ComfyUI 时工作台可以按内置参数尝试启动。如果已有自定义显卡、模型目录或启动参数，请先用原来的入口启动对应的 ComfyUI。关闭工作台窗口不影响独立运行的 ComfyUI。

## 四种直连方式

| 模式 | 需要填写或选择 | 预期 |
| --- | --- | --- |
| 06 文生图 · 标准 | 动作、人物、场景，或指定穿搭 | 1024 × 1536，参考图只用于识别和对照 |
| 06 文生图 · 2K 精修 | 同上，自动切换精修 | 1344 × 2016 |
| 09 图生图 · 剧情延展 | 原图、编辑后的下一步动作，可跟随原图比例 | 从 0.24 开始，想增大变化可调到 0.38 或 0.60 |
| 09 图生图 · 更换人物 | 原图和新人物的外貌、发色 | 自动人物蒙版，默认保留原衣，也可指定穿搭 |

- **人物与服装**　展开「人物与场景模板」保存常用词。06 和 09 换人共用 16 项穿搭设置。左右以人物自己的方向为准。换人会尽量保留动作、视线和场景，复杂遮挡、袖口和头发边缘仍需检查。
- **指定发色**　把发色和发型分开写，例如 `adult botanist, teal hair, bob haircut, amber eyes`。蒙版按发色词引导上色。工作台会拆开常见的 `teal bob haircut` 这类写法，可展开「查看本次发送的提示词」核对。大幅改变头发长度、添加眼镜等细节仍受原图轮廓影响。
- **动作与道具**　RTMPose 提供骨架，规则层整理动作。WD14 根据单人图给出桌椅、纸笔和书写等建议。「只识别」可以选择是否采用，「识别并生图」会采用已勾选的建议。道具栏可以手动修正。未识别到有效动作时不会自动提交生图。识别不确定时请先核对提示。
- **视频和 SDXL**　切到视频模式可得到 Wan 动作句或首尾帧与过渡句。当前 08、10 和 SDXL 使用复制方式。配音、对口型和视频衔接在 [视频工具包](https://github.com/fenskd25-glitch/comfyui-anime-workflow-notes/tree/main/video-kit) 中设置。
- **中文描述**　可选功能，依赖已在本机运行的 Ollama 和 `qwen3:8b`。安装器不会下载语言模型，图片和视频识别无需 Ollama。

## 目录、模型与隐私

- ActionPose 使用解压目录中的 `local` 保存本机配置、人物模板、独立依赖和临时文件。ComfyUI 的公开工作流安装在 `user/default/workflows/AnimaKit` 下。工作台读取这里的 06、09，不读取用户另存的同名草稿。
- 识别使用 [RTMLib](https://pypi.org/project/rtmlib/0.0.16/)、[YOLOX 和 RTMPose](https://huggingface.co/Tau-J/RTMPose/tree/main/rtmposev1/onnx_sdk) 及 [WD14](https://huggingface.co/SmilingWolf/wd-swinv2-tagger-v3)。连接模式直接复用 ComfyUI 中的姿势模型与 WD14，额外的人体检测模型位于 `local/models/detection`。下载时固定版本并校验 SHA-256。
- 生图所需的 [Anima](https://huggingface.co/circlestone-labs/Anima)、[UltraSharp](https://huggingface.co/Kim2091/UltraSharp) 和其他模型见[图片包说明](https://github.com/fenskd25-glitch/comfyui-anime-workflow-notes/blob/main/image-kit/README.md)。使用前请阅读各上游许可，尤其注意非商用限制。
- 联网安装会从 Python 包索引和 Hugging Face 获取缺项。工作台只监听本机，推理不需要公网服务。06 发送提示词和工作流参数，09 还会将原图在本机重新编码，用内容摘要命名后存到 ComfyUI 的 `input/ActionPose`。成图在 `output/ActionPose`。输入、输出与任务历史均由本机保管。
- 对外分享请使用发布页的原始 ZIP，避免把用过的安装目录重新打包。已有 ComfyUI 实例可能把提示词写进成图，公开图片时请先检查图片属性和画面。工作台自行启动 ComfyUI 时使用 `--disable-metadata`。

## 遇到问题

| 现象 | 怎么处理 |
| --- | --- |
| 启动后找不到依赖 | 用同一个安装入口检查缺项。换了 Python 或移动 ComfyUI 后重新配置 |
| ComfyUI 已连接但节点缺失 | 确认工作台端口指向刚安装节点的那套实例，重启该实例，再按助手指南检查服务和节点 |
| 黄框为空 | 用肢体更完整的图重试，或检查双人模式。不要强行给拒识图片编写动作 |
| 动作有了但画面不对 | 先选只识别，检查道具与服装，编辑黄框后再生成。09 想保留布局时减小变化 |
| 默认端口被占用 | 在安装命令里设置 `--port` 与 `--comfy-port`，两者应不同 |

**English** · Extract the ZIP, drop the existing ComfyUI portable folder onto `Install-Windows.cmd`, review the missing files and select 1 to set up. Restart ComfyUI after adding nodes. Open `Start-ActionPose.cmd` for recognition and side-by-side generation. For CPU-only recognition use `python install.py --standalone --wizard`. See [AGENTS.md](AGENTS.md) for CLI setup.
