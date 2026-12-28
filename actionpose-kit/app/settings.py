"""Paths are resolved on the recipient's machine. No network configuration is shipped."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / "local"
sys.path.insert(0, str(LOCAL / "packages"))
CONFIG = LOCAL / "config"
OUT = LOCAL / "out"
IMAGE_KIT = ROOT / "image-kit"
if not IMAGE_KIT.is_dir():
    IMAGE_KIT = ROOT.parent / "image-kit"

SETTINGS = LOCAL / "settings.json"
if not SETTINGS.is_file():
    raise RuntimeError("请先运行安装程序，完成本机配置。")
values = json.loads(SETTINGS.read_text(encoding="utf-8"))
PORT = int(values["port"])
COMFY_PORT = int(values["comfy_port"])
COMFY_ROOT = Path(values["comfy_root"]) if values.get("comfy_root") else None
COMFY_PYTHON = values["python"]
MODELS = LOCAL / "models"
SHARED = COMFY_ROOT / "models" if COMFY_ROOT else MODELS
DETECTOR = MODELS / "detection/yolox_m_8xb8-300e_humanart-c2c7a14a.onnx"
POSE_MODEL = SHARED / "detection/rtmpose-m_simcc-body7_pt-body7_420e-256x192-e48f03d0_20230504.onnx"
