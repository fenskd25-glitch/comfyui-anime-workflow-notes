# Anima Image Kit · AI 助手安装说明

适用范围为本目录的两个工作流和六个配套节点文件。目标是在使用者选定的现有 ComfyUI 环境里配置并验证。可以用中文或使用者的语言说明结果。

## 获取和定位

1. 如果还没有本包，请从 [GitHub Releases](https://github.com/fenskd25-glitch/comfyui-anime-workflow-notes/releases/latest) 下载 `anima-image-kit.zip`。对照发布说明中的 SHA-256 检查压缩包后完整解压。若来自仓库源码，进入 `image-kit`。
2. 找到用户实际运行的 ComfyUI。使用已知启动入口或安装目录，优先读取本机现有配置。多个实例无法区分时，请用户指定目标。不要新装第二套或改动无关服务。若没有 ComfyUI，先说明[官方安装选项](https://docs.comfy.org/installation/comfyui_portable_windows)。
3. 目标可以是含 `ComfyUI` 和 `python_embeded` 的便携版根目录，也可以是包含 `custom_nodes` 和 `models` 的 ComfyUI 目录。下面的 `python` 指目标环境解释器。Windows 便携版使用 `python_embeded/python.exe`，源码版通常使用自身的虚拟环境。必要时额外传入 `--python "解释器路径"`，不要把依赖装进无关的系统 Python。

## 检查和安装

在 `install.py` 所在目录执行。把 `COMFY_ROOT` 替换成真实路径，保留路径引号。以下命令不依赖特定盘符。

```sh
python install.py --comfy "COMFY_ROOT" --check --json
```

- 读取 `missing_files`、`missing_packages`、`missing_models`、`download_bytes`、`conflicts` 和 `wrong_models`。报告只列相对文件名。已有模型在自定义目录时，先核对本机模型映射和 [models.json](models.json)，避免重复下载。
- 检查当前用户的授权范围。完整下载约 6.39 GB，涉及 [Anima](https://huggingface.co/circlestone-labs/Anima) 和 [UltraSharp](https://huggingface.co/Kim2091/UltraSharp) 的非商用条款。确认用户接受上游条款，且允许安装依赖及下载缺项后，再用完整命令。已明确同意的步骤无需重复确认。
- 离线安装只运行第一条。完整安装运行第二条，依赖和下载标志也可按需分别使用。不要同时运行两条。

```sh
python install.py --comfy "COMFY_ROOT" --install --json
python install.py --comfy "COMFY_ROOT" --install --deps --download --verify --json
```

`--deps` 只补缺少的 CPU ONNX Runtime。下载器读取固定版本和 SHA-256，支持断点续传。手动下载姿态模型时先校验压缩包，再提取其中的 `end2end.onnx`，按清单改名并核对解压后的哈希。不要覆盖不同版本的用户文件。若发生冲突，列出冲突项和可选处理方式。

## 验收

- 文件就位后，按用户许可和原有参数启动或重启对应的 ComfyUI。在队列运行时避免打断任务。请先确认实际端口，下面仅示范默认端口。
- 运行 `python install.py --comfy "COMFY_ROOT" --check --verify --probe 8188 --json`。`--probe` 只读取本机节点清单，不提交生成任务。确认 `ready` 为真、`missing_nodes` 为空。没有运行实例时省略 `--probe`，把运行时验证列为待验。
- 若用户要求试画，打开工作流列表的 `AnimaKit` 文件夹。用 06 关闭 2K 生成一张标准图。选取这张图作为 09 的输入，先试「只识别原衣」，再按需要切回生成模式。以保存节点返回的成图为准。不要把蒙版预览当作成图。

退出码 `0` 表示请求的检查通过，`2` 表示仍有缺项或未继续，`1` 表示执行出错。用 `--json` 时读取标准输出中的 JSON，下载进度在标准错误。答复时分开列出已安装、缺项、是否重启、节点检查和实际出图。无需回传任何本机图片、提示词、凭据或网络配置。

## English quick reference

Identify the user's working ComfyUI Python and root. Run the JSON check first. Reuse existing models and respect the upstream model terms. Use the offline or full install command above as authorized. Keep existing files on conflict. After restart, use the local probe and report file checks separately from actual render tests. The installer never submits prompts.
