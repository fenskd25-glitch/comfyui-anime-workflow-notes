# 安装 Wan Video Kit 的助手指南

本说明仅针对 08 和 10。以用户选定的 ComfyUI 和安装范围为准。交付时说明完成了文件安装、运行时加载和实际出片中的哪些步骤。

## 取包和选择版本

1. 在[正式发布页](https://github.com/fenskd25-glitch/comfyui-anime-workflow-notes/releases/latest)下载 `wan-video-kit.zip`。核对该文件在发布说明中的 SHA-256，完整解压到单独的目录。只需要视频就无需下载图片包。
2. 有现成视频，只需配音、轻量对口型、直接拼接或淡入淡出时可用 `--lite`，全缺时约 44.6 MB 模型。需要从图片生成、续写或 AI 自然过渡时用完整版，模型全缺约 18.25 GB。同一台机器可以先装轻量版，后装完整版。
3. 定位用户指定的 ComfyUI。便携版可传入含 `ComfyUI` 和 `python_embeded` 的目录，源码版传入含 `main.py` 和 `custom_nodes` 的目录。没有 ComfyUI 时先参考[官方指南](https://docs.comfy.org/installation/comfyui_portable_windows)。
4. 在解压后的 `install.py` 所在目录工作。下文的 `python` 指目标 ComfyUI 的解释器，便携版通常为 `python_embeded/python.exe`。请用实际目录替换 `COMFY_ROOT`。解释器有多个时加 `--python "实际解释器路径"`。

## 检查

以下命令以轻量版为例。**要安装完整版时，在每一步都去掉 `--lite`**。

```sh
python install.py --comfy "COMFY_ROOT" --lite --check --json
```

- 查看 `edition`、`missing_files`、`missing_packages`、`missing_gguf`、`missing_models`、`download_bytes`、`conflicts`、`wrong_models`。退出码 0 表示本次检查就绪，2 表示仍有缺项或取消，1 表示执行错误。默认按名称和大小检查模型，可加 `--verify` 校验 SHA-256。
- 先检查现有模型和额外模型目录，核对 [models.json](models.json)。若已配置外部路径，自动检查可能提示缺项，按实际情况处理。不同内容的同名文件由用户决定如何保留，避免覆盖或重复安装。
- 把缺项、下载量和 [README 中的来源与条款](README.md) 告诉用户。仅在已获相应授权后安装依赖、获取外部节点、下载模型或重启。已授权的动作无需重复确认。

## 安装

只复制本地节点与工作流时运行下行。缺模型时返回 2 是正常的。

```sh
python install.py --comfy "COMFY_ROOT" --lite --install --json
```

用户同意补齐缺项时，改用下行。两条安装命令选一条即可。

```sh
python install.py --comfy "COMFY_ROOT" --lite --install --deps --download --verify --json
```

`--deps` 用目标环境的 pip 补齐依赖。完整版还会按需获取固定版本的 ComfyUI-GGUF。`--download` 读取清单，校验模型大小和散列。需要分开授权时可单独使用这些参数。安装器不修改服务端口、启动项或现有工作流。

## 验收

安装后按用户授权启动或重启对应实例，保留原参数，避免打断正在运行的队列。用实际本机端口替换下方的 `PORT`。

```sh
python install.py --comfy "COMFY_ROOT" --lite --check --verify --probe PORT --json
```

1. 确认 `ready` 为真，`missing_nodes` 为空。`--probe` 只查本机节点列表，也会核对口型实现 `AnimeAudioLipSync`。若服务未启动，省去该参数并注明未验证运行时。
2. 从「工作流 → WanVideoKit」打开对应的 08 和 10。核对下拉框能切换，画布没有缺失节点。运行测试时使用已授权的本地素材。不要把原图、录音、视频、含地址的日志或工作流历史发到外部。
3. **08**　用短视频和不长于原片的音频，选择「轻量对口型」。预览十字位置，关闭预览后运行。核对成片的画面、音轨、实际嘴部变化与定位帧数。完整版可以再用一张图、无声、约 3 秒检查构图。只有实际生成成功才能记为模型出片。
4. **10**　用两段短片运行直接拼接，再检查叠化选项。示例中 A 为 49 帧，B 为 77 帧，均为 16 fps，无多余尾音。直接拼接应有 126 帧，叠化半秒应有 118 帧。AI 自然过渡仅在完整版提供，标准档净插 23 帧。
5. 核对输出目录 `output/WanVideoKit`。对外报告只给必要的相对路径、缺项和结果。未经用户同意不公开素材与生成结果。

**English** · Use the target ComfyUI interpreter and replace the directory and port placeholders. Keep `--lite` for post-production, remove it everywhere for full Wan. Inspect missing files and download size first. Get permission before installing dependencies, downloading weights or restarting. Verify the nodes, then distinguish preview checks from exported clips.
