# ActionPose 安装与 ComfyUI 接入指南

这份指南用于在使用者自己的电脑上安装 ActionPose。以使用者指定的 ComfyUI、版本和授权范围为准。当前自动生图支持 06 标准、06 精修、09 剧情延展和 09 更换人物。Wan 与 SDXL 生成可复制提示词。

## 取得完整包

1. 打开[发布页](https://github.com/fenskd25-glitch/comfyui-anime-workflow-notes/releases/latest)，下载 `actionpose-comfyui-kit.zip`。用发布页对应的 SHA-256 核对文件。例如在 PowerShell 中执行 `Get-FileHash -Algorithm SHA256 -LiteralPath .\actionpose-comfyui-kit.zip`。
2. 解压到用户可写的独立目录，进入含 `run.py`、`install.py` 和本指南的文件夹。保留 `image-kit` 子目录。使用仓库检出时，进入 `actionpose-kit`，保留同级的 `image-kit`。**只运行工作台根目录的安装器**，它会调用图片包的安装逻辑。
3. 查找用户指定的 ComfyUI 和实际 Python。优先保留现有启动方式、参数与模型目录。便携版的解释器通常为 `python_embeded/python.exe`，源码版通常在自己的虚拟环境里。确认现有端口与队列。若有多套安装，先确认目标，避免混装。
4. 以下命令中的 `python` 表示目标解释器。用真实的便携版根目录或含 `main.py`、`models`、`custom_nodes` 的 ComfyUI 目录替换 `COMFY_ROOT`，保留路径引号。需要显式选择解释器时加 `--python "解释器路径"`。源码版请使用实际虚拟环境中的可执行文件。

## 先检查缺项

```sh
python install.py --comfy "COMFY_ROOT" --check --json
```

- 查看 `mode`、`configured`、`missing_files`、`actionpose_packages`、`missing_packages`、`actionpose_models`、`missing_models`、`download_bytes`、`conflicts` 和 `wrong_models`。退出码 0 表示本次检查通过，2 表示尚有缺项或交互取消，1 表示执行出错。首次尚未生成配置时 `ready` 会是 false。
- 端口默认用 8765 和 8188。若已有服务使用其他端口，在检查与安装命令中都传 `--port 工作台端口 --comfy-port ComfyUI端口`。只连接本机，无需公网地址、反向代理或开放外网访问。
- 完整新装约 6.48 GB 模型，若已有同版本 AnimaKit，通常仅补约 94.2 MB。先核对 [识别模型](models.json) 和包内 `image-kit/models.json`。额外模型路径由使用者现有配置决定，清单按标准目录检测，有外部映射时先确认能否复用。若出现冲突，报告相对路径和差异，不要直接改写。
- 告知用户当前缺项、下载量和 [README 所列的模型条款](README.md)。在授权范围内补齐依赖及模型，已有明确授权的步骤无需重复询问。不要改动已有的工作流草稿、人物模板、模型权重或外部服务。

## 配置工作台

已获授权补齐缺项时运行下行。新下载的模型会校验 SHA-256，`--verify` 也会核对已有模型。

```sh
python install.py --comfy "COMFY_ROOT" --install --deps --download --verify --json
```

仅做离线配置时用下行。缺模型或 Python 包时返回 2，继续说明缺项。

```sh
python install.py --comfy "COMFY_ROOT" --install --json
```

- 两条命令选一条。按授权可独立传入 `--deps` 或 `--download`。识别依赖放在工作台 `local/packages` 中。若 ComfyUI 图片节点缺 ONNX Runtime，图片安装器会在目标 Python 中补齐它。工作台生成的连接配置在 `local/settings.json`。
- 默认安装公开工作流到 `user/default/workflows/AnimaKit`，同时安装共用服装和人物蒙版节点。工作台读取安装在此处的 JSON。保留独立的本机创作版本，不要把自己的参考图或另存文件混进公开示例。
- 只需识别且用户不要求连接 ComfyUI 时，把上述命令的 `--comfy "COMFY_ROOT"` 换成 `--standalone`，使用支持 pip 的 Python。此时模型约 613 MB。用户需要直连但暂时没有 ComfyUI 时，说明[官方安装方法](https://docs.comfy.org/installation/comfyui_portable_windows)，独立版不能代替直连验收。

## 启动、核对和交付

1. 检查队列。已运行的 ComfyUI 若刚装新节点，在允许重启且队列空闲时按原参数重启。已有自定义参数时先由原入口启动。普通便携版也可以在工作台点「启动 ComfyUI」。工作台只连接已配置的本机端口。
2. Windows 双击 `Start-ActionPose.cmd`。命令行或无浏览器验收可运行 `python run.py --no-browser`，保持进程运行，按设置的端口访问工作台。启动只加载识别引擎，第一次生图才需要 ComfyUI 模型。
3. 在第二个终端执行下行。安装后省略目录和端口会读取已保存的配置。

```sh
python install.py --check --verify --probe --json
```

4. 直连版应有 `mode=comfy`、`ready=true`、`workbench_online=true`、`comfy_online=true` 和空的 `missing_nodes`。探测只读，不提交任务。若服务未启动，去掉 `--probe` 并将运行时验收列为待验。
5. 使用经授权的单人测试图，点「只识别」，检查动作框和三种格式。识别置信度不足时允许提示或拒识。选择「指定穿搭」验证能读取服装字段。只有用户同意生成时，再选 09 剧情延展或 06 标准，点「识别并生图」，核对右侧成图、实际尺寸与下载入口。检查最终保存节点 9 的输出，避免把蒙版预览当作成图。无需重复生成已有验收结果。
6. 回报实际通过的层次，包括文件配置、服务连接、CPU 识别和真实出图。保留启动入口，说明生成图在 ComfyUI 的 `output/ActionPose`。不要对外发送配置文件、账号、地址、完整日志、素材、提示词或生成结果。

**English** · Use the desired ComfyUI Python. Inspect first, then run the authorized installation command. Keep the bundled image kit intact. Verify the local services with `--probe`, and report whether a real generated image appeared separately from the node checks.
