"""Submit the saved local 06/09 workflows to ComfyUI from ActionPose."""
import base64
import hashlib
import json
import math
import secrets
import subprocess
from pathlib import Path
from urllib import error, parse, request
from uuid import UUID

import settings

ROOT = settings.COMFY_ROOT
FLOWS = ROOT / "user/default/workflows/AnimaKit" if ROOT else None
HOST = f"http://localhost:{settings.COMFY_PORT}"
LOCAL = request.build_opener(request.ProxyHandler({}))
FILES = {"06": "06-Anima-Text-to-Image.json", "09": "09-Anima-Image-to-Image.json"}
MODES = {"standard": "06", "2k": "06", "story": "09", "replace": "09"}
# These older 2K nodes saved widget values but no widget names.
LEGACY_WIDGETS = {
    "UpscaleModelLoader": ["model_name"],
    "ImageScaleBy": ["upscale_method", "scale_by"],
    "VAEEncodeTiled": ["tile_size", "overlap", "temporal_size", "temporal_overlap"],
    "VAEDecodeTiled": ["tile_size", "overlap", "temporal_size", "temporal_overlap"],
}


def _request(path, data=None, *, content_type="application/json", timeout=10, binary=False):
    if ROOT is None:
        raise ValueError("当前仅安装了识别功能，请用安装程序接入本机 ComfyUI。")
    if isinstance(data, dict):
        data = json.dumps(data, ensure_ascii=False).encode("utf-8")
    req = request.Request(HOST + path, data=data, headers={"Content-Type": content_type})
    try:
        with LOCAL.open(req, timeout=timeout) as resp:
            return resp.read() if binary else json.load(resp)
    except error.HTTPError as exc:
        if exc.code == 404 and path.startswith("/api/jobs/"):
            raise ValueError("ComfyUI 中已找不到这次任务，请查看历史记录。") from exc
        try:
            body = json.loads(exc.read())
        except ValueError:
            body = {}
        problems = body.get("node_errors") or {}
        for key, info in problems.items():
            for item in info.get("errors", []):
                reason = item.get("details") or item.get("message")
                raise ValueError(f"ComfyUI 节点 #{key} · {reason}") from exc
        reason = body.get("error", "")
        if isinstance(reason, dict):
            reason = reason.get("message")
        raise ValueError(reason or f"ComfyUI 返回 HTTP {exc.code}") from exc
    except OSError as exc:
        raise ConnectionError("未连接到本机 ComfyUI，请启动后重试。") from exc


def status():
    if ROOT is None:
        return {"online": False, "enabled": False}
    try:
        info = _request("/prompt", timeout=2)
    except ConnectionError:
        return {"online": False}
    return {"online": True, "remaining": info["exec_info"]["queue_remaining"]}


def start():
    if ROOT is None or not (ROOT / "main.py").is_file():
        raise ValueError("请先完成安装，或手动启动已配置的 ComfyUI。")
    if status()["online"]:
        return {"online": True}
    args = [settings.COMFY_PYTHON, "-s", "main.py", "--lowvram",
            "--port", str(settings.COMFY_PORT), "--disable-auto-launch", "--disable-metadata"]
    if Path(settings.COMFY_PYTHON).parent.name == "python_embeded":
        args.append("--windows-standalone-build")
    subprocess.Popen(args, cwd=ROOT, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return {"online": False}


def _flow(family):
    if FLOWS is None:
        raise ValueError("当前仅安装了识别功能，请先配置 ComfyUI。")
    path = FLOWS / FILES[family]
    if not path.is_file():
        raise ValueError(f"找不到已保存的 {family} 工作流，请检查 {path.name}。")
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _widget_names(node):
    names = [i["name"] for i in node["inputs"] if "widget" in i]
    return names or LEGACY_WIDGETS.get(node["type"], [])


def wardrobe():
    schema = _request("/object_info/AnimaWardrobe06")["AnimaWardrobe06"]["input"]["required"]
    node = next(n for n in _flow("06")["nodes"] if n["id"] == 162)
    fields = []
    for key, value in zip(_widget_names(node), node["widgets_values"]):
        if key == "mode":
            continue
        spec = schema[key][1]
        fields.append({"key": key, "name": spec["display_name"],
                       "options": spec.get("options"), "value": value})
    return {"fields": fields}


def api_prompt(flow):
    """Convert these LiteGraph workflows, including linked widgets and bypassed LoRAs."""
    nodes = {n["id"]: n for n in flow["nodes"]}
    sources = {link[0]: (link[1], link[2]) for link in flow["links"]}

    def source(link):
        nid, slot = sources[link]
        while nodes[nid]["mode"] == 4:
            bypass = nodes[nid]
            if bypass["type"] != "LoraLoaderModelOnly":
                raise ValueError(f"请在 ComfyUI 恢复被旁路的节点 #{nid}。")
            nid, slot = sources[bypass["inputs"][0]["link"]]
        return [str(nid), slot]

    graph = {}
    for nid, node in nodes.items():
        kind = node["type"]
        if kind in ("Note", "MarkdownNote") or node["mode"] in (2, 4):
            continue
        values = list(node.get("widgets_values") or [])
        if kind == "KSampler":
            values.pop(1)  # The seed control is editor-only.
        inputs = dict(zip(_widget_names(node), values))
        if kind == "LoadImage":
            inputs.pop("upload", None)
        for field in node["inputs"]:
            if field.get("link") is not None:
                inputs[field["name"]] = source(field["link"])
        graph[str(nid)] = {"class_type": kind, "inputs": inputs}
    return graph


def _upload(encoded):
    import cv2
    import numpy as np

    raw = base64.b64decode(encoded, validate=True)
    image = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError("读不到原图，请重新选择图片。")
    png = cv2.imencode(".png", image, [cv2.IMWRITE_PNG_COMPRESSION, 3])[1].tobytes()
    filename = hashlib.sha256(png).hexdigest()[:24] + ".png"
    boundary = secrets.token_hex(16)
    head = (f'--{boundary}\r\nContent-Disposition: form-data; name="subfolder"\r\n\r\n'
            f'ActionPose\r\n--{boundary}\r\nContent-Disposition: form-data; name="image"; '
            f'filename="{filename}"\r\nContent-Type: image/png\r\n\r\n')
    form = head.encode() + png + f"\r\n--{boundary}--\r\n".encode()
    saved = _request("/upload/image", form, content_type="multipart/form-data; boundary=" + boundary, timeout=45)
    return saved["subfolder"] + "/" + saved["name"], image.shape[1], image.shape[0]


def prepare(data, original=None):
    mode = data["mode"]
    family = MODES[mode]
    action = data.get("action", "").strip()
    if not action:
        raise ValueError("动作为空，请先识别图片或填写动作。")
    flow = _flow(family)
    nodes = {n["id"]: n for n in flow["nodes"]}

    def put(nid, value):
        nodes[nid]["widgets_values"][0] = value

    human = data.get("character", "").strip()
    story = mode == "story"
    replace = mode == "replace"
    if replace and not human:
        raise ValueError("请先填写要换成的新人物。")
    if family == "09":
        if not original:
            raise ValueError("09 需要一张原图。请先选择并识别图片。")
        filename, width, height = original
        put(11, filename)
        put(70, False)  # No painted story mask is provided by ActionPose.
        put(110, replace)
        put(111, ", ".join([human, action]) if replace else "")
        put(160, "自动识别 · 保留手势")
        if story and data.get("follow", True):
            area = nodes[21]["widgets_values"][0] * nodes[22]["widgets_values"][0]
            scale = math.sqrt(area / (width * height))
            put(21, max(16, round(width * scale / 16) * 16))
            put(22, max(16, round(height * scale / 16) * 16))
        if story:
            put(32, data["quality"])
            strength = {"close": 0.24, "gentle": 0.38, "medium": 0.60}.get(data.get("strength"))
            if strength is not None:
                nodes[7]["widgets_values"][6] = strength
        prefixes = (151, 152)
    else:
        put(70, mode == "2k")
        prefixes = (75, 76)

    # Replace sample text, including inactive story inputs.
    put(30, "" if replace else human)
    scene = data.get("scene", "").strip() if family == "06" else ""
    put(31, "" if replace else ", ".join(filter(None, [action, scene])))
    put(33, "" if replace else data.get("extra", ""))
    for nid in prefixes:
        put(nid, "ActionPose/" + nodes[nid]["widgets_values"][0].split("/")[-1])
    wear = data.get("wear", "workflow")
    if not story:
        if wear == "design":
            put(162, "指定穿搭")
            node = nodes[162]
            for i, key in enumerate(_widget_names(node)):
                if key != "mode" and key in data.get("outfit", {}):
                    node["widgets_values"][i] = data["outfit"][key]
        elif wear == "keep" and replace:
            put(162, "保留原衣换人")
        elif wear == "prompt" or nodes[162]["widgets_values"][0] == "只识别原衣 · 不生图":
            put(162, "沿用原提示词")
    for node in nodes.values():
        if node["type"] == "KSampler" and node["widgets_values"][1] == "randomize":
            put(node["id"], secrets.randbits(50))

    return {"prompt": api_prompt(flow)}


def generate(data):
    family = MODES.get(data.get("mode"))
    if not family:
        raise ValueError("请选择 06 或 09 的生图模式。")
    if not data.get("action", "").strip():
        raise ValueError("没有可用动作，未提交生图。")
    source = data.get("image") if family == "09" else None
    payload = prepare(data, _upload(source) if source else None)
    result = _request("/prompt", payload, timeout=45)
    return {"id": result["prompt_id"]}


def job(job_id):
    info = _request("/api/jobs/" + str(UUID(job_id)))
    state = info["status"]
    if state == "completed":
        images = info.get("outputs", {}).get("9", {}).get("images", [])
        for img in images:
            if img["type"] == "output" and img.get("subfolder") == "ActionPose":
                name = img["filename"]
                return {"status": state, "filename": name,
                        "url": "/api/comfy/image?name=" + parse.quote(name)}
        raise ValueError("任务已结束，但保存节点没有返回成图，请检查 ComfyUI。")
    if state == "failed":
        messages = (info.get("execution_status") or {}).get("messages", [])
        for kind, detail in reversed(messages):
            if kind == "execution_error":
                reason = detail.get("exception_message", "").strip().splitlines()
                return {"status": state, "error": f"节点 #{detail.get('node_id')} · " +
                        (reason[0][:240] if reason else "运行失败")}
        return {"status": state, "error": "生图失败，请查看 ComfyUI 执行记录。"}
    return {"status": state}


def cancel(job_id):
    return _request("/api/jobs/" + str(UUID(job_id)) + "/cancel", {})


def image(name):
    if not name.lower().endswith(".png") or Path(name).name != name:
        raise ValueError("成图文件名无效。")
    return _request("/view?" + parse.urlencode(
        {"filename": name, "type": "output", "subfolder": "ActionPose"}), binary=True, timeout=35)
