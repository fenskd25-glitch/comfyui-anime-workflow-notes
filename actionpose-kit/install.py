"""Set up ActionPose and optionally the included Anima 06 and 09 workflows."""
import argparse
import json
from pathlib import Path
import runpy
import subprocess
import sys
from types import SimpleNamespace
import urllib.request

ROOT = Path(__file__).resolve().parent
LOCAL = ROOT / "local"
CONFIG = LOCAL / "settings.json"
PACKAGES = LOCAL / "packages"
KIT = ROOT / "image-kit"
if not KIT.is_dir():
    KIT = ROOT.parent / "image-kit"
image = SimpleNamespace(**runpy.run_path(str(KIT / "install.py")))
MODELS = json.loads((ROOT / "models.json").read_text(encoding="utf-8"))
PYTHON_PACKAGES = {
    "rtmlib": "rtmlib==0.0.16",
    "cv2": "opencv-contrib-python-headless>=4.10",
    "onnxruntime": "onnxruntime>=1.18",
    "numpy": "numpy>=1.24",
    "tqdm": "tqdm>=4.65",
}


def choose(opts):
    old = json.loads(CONFIG.read_text(encoding="utf-8")) if CONFIG.is_file() else {}
    folder = opts.comfy or old.get("comfy_root")
    standalone = opts.standalone or (not opts.comfy and old.get("comfy_root") == "")
    root = None if standalone else image.locate(folder)
    supplied = opts.python
    if not supplied and not (opts.comfy or opts.standalone):
        supplied = old.get("python")
    python = image.python_for(root, supplied) if root else str(Path(supplied or sys.executable).absolute())
    if not Path(python).is_file():
        raise ValueError("Python not found. Pass --python with the intended interpreter.")
    cfg = {
        "comfy_root": str(root) if root else "",
        "python": python,
        "port": opts.port if opts.port is not None else old.get("port", 8765),
        "comfy_port": opts.comfy_port if opts.comfy_port is not None else old.get("comfy_port", 8188),
    }
    if not all(1 <= cfg[k] <= 65535 for k in ("port", "comfy_port")) or (root and cfg["port"] == cfg["comfy_port"]):
        raise ValueError("Choose separate valid local ports for ActionPose and ComfyUI.")
    return root, cfg


def missing(python):
    code = """
import sys, json, importlib.util
sys.path.insert(0, sys.argv[1])
print(json.dumps([name for name in sys.argv[2:] if not importlib.util.find_spec(name)]))
"""
    return json.loads(subprocess.check_output(
        [python, "-s", "-c", code, str(PACKAGES), *PYTHON_PACKAGES], text=True))


def inspect(root, cfg, verify):
    status = image.inspect(root, cfg["python"], verify) if root else {
        "missing_files": [], "conflicts": [], "missing_models": [], "wrong_models": [],
        "missing_packages": [], "download_bytes": 0, "model_check": "sha256" if verify else "size",
    }
    status["mode"] = "comfy" if root else "standalone"
    status["actionpose_packages"] = missing(cfg["python"])
    status["port"] = cfg["port"]
    status["comfy_port"] = cfg["comfy_port"] if root else None
    status["configured"] = CONFIG.is_file() and json.loads(CONFIG.read_text(encoding="utf-8")) == cfg
    status["actionpose_models"] = []
    # Connected mode uses the pose estimator and WD14 already managed by the image kit.
    for item in MODELS[:1] if root else MODELS:
        path = LOCAL / "models" / item["path"]
        if not path.exists():
            status["actionpose_models"].append(item["path"])
            status["download_bytes"] += item.get("archive_size", item["size"])
        elif not path.is_file() or path.stat().st_size != item["size"] or (
                verify and image.digest(path) != item["sha256"]):
            status["wrong_models"].append("local/models/" + item["path"])
    status["ready"] = status["configured"] and not any(status[name] for name in (
        "missing_files", "conflicts", "missing_models", "wrong_models", "missing_packages",
        "actionpose_packages", "actionpose_models"))
    return status


def add_packages(python, names):
    if not names:
        return
    cmd = [python, "-s", "-m", "pip", "install", "--disable-pip-version-check",
           "--target", str(PACKAGES), "--only-binary=:all:", "--no-user", "--no-compile"]
    base = [PYTHON_PACKAGES[name] for name in names if name != "rtmlib"]
    if base:
        subprocess.run(cmd + base, check=True, stdout=sys.stderr)
    if "rtmlib" in names:
        # Use one OpenCV wheel for the cv2 namespace. RTMLib otherwise requests two.
        subprocess.run(cmd + ["--no-deps", PYTHON_PACKAGES["rtmlib"]],
                       check=True, stdout=sys.stderr)


def install(root, cfg, plan, opts):
    if plan["conflicts"] or plan["wrong_models"]:
        raise ValueError("Resolve file conflicts before setup. Existing files were not replaced.")
    LOCAL.mkdir(exist_ok=True)
    if root:
        image.install(root, cfg["python"], plan, opts.deps, opts.download)
    if opts.deps:
        names = missing(cfg["python"])
        add_packages(cfg["python"], names)
    if opts.download:
        for item in MODELS:
            if item["path"] in plan["actionpose_models"]:
                image.fetch(item, LOCAL / "models" / item["path"])
    CONFIG.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (LOCAL / "python.txt").write_text(cfg["python"] + "\n", encoding="utf-8")


def probe(root, cfg, report):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(f"http://localhost:{cfg['port']}/api/health", timeout=6) as r:
            health = json.load(r)
        report["workbench_online"] = (health.get("service") == "ActionPose" and
                                      health.get("comfy_configured") == bool(root))
    except (OSError, ValueError):
        report["workbench_online"] = False
    report["ready"] &= report["workbench_online"]
    if root:
        try:
            report["missing_nodes"] = image.probe(cfg["comfy_port"])
            report["comfy_online"] = True
        except (OSError, ValueError):
            report["comfy_online"] = False
        report["ready"] &= report["comfy_online"] and not report.get("missing_nodes")


def display(report):
    log = image.log
    log("ActionPose + ComfyUI" if report.get("mode") == "comfy" else "ActionPose")
    for key in ("actionpose_packages", "missing_packages", "actionpose_models", "missing_models",
                "missing_files", "wrong_models", "conflicts", "missing_nodes"):
        if report.get(key):
            log(key + "\n  " + "\n  ".join(report[key]))
    if "download_bytes" in report:
        log(f"缺少模型的下载量 / Model downloads  {report['download_bytes'] / 1e6:.1f} MB")
    for key in ("workbench_online", "comfy_online", "error"):
        if key in report:
            log(f"{key}  {report[key]}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    target = parser.add_mutually_exclusive_group()
    target.add_argument("--comfy", help="ComfyUI root or its portable parent")
    target.add_argument("--standalone", action="store_true", help="Recognition and prompt copying only")
    parser.add_argument("--python", help="Target interpreter, normally ComfyUI's own Python")
    parser.add_argument("--port", type=int, help="Workbench port, default 8765")
    parser.add_argument("--comfy-port", type=int, help="ComfyUI port, default 8188")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="Inspect without changes (default)")
    mode.add_argument("--install", action="store_true", help="Configure and copy missing files")
    mode.add_argument("--wizard", action="store_true", help="Choose setup interactively")
    parser.add_argument("--deps", action="store_true", help="Install missing Python packages")
    parser.add_argument("--download", action="store_true", help="Download missing model files")
    parser.add_argument("--verify", action="store_true", help="Check hashes of existing models")
    parser.add_argument("--probe", action="store_true", help="Check running services and ComfyUI nodes")
    parser.add_argument("--json", action="store_true", help="Emit one JSON report")
    opts = parser.parse_args()
    if (opts.deps or opts.download) and not opts.install:
        parser.error("--deps and --download require --install")
    report = {"ready": False}
    try:
        root, cfg = choose(opts)
        report = inspect(root, cfg, opts.verify)
        if opts.wizard:
            image.log("ComfyUI  " + (str(root) if root else "未接入"))
            image.log("Python   " + cfg["python"])
            if not report["ready"]:
                display(report)
                image.log("\n请先阅读 README 中的依赖、模型来源与许可。")
                image.log("1  补齐缺项 / Install missing packages, models and files")
                image.log("2  离线配置 / Files only, no downloads")
                choice = input("选择 1 或 2，按 Enter 退出 / Select 1, 2 or Enter: ").strip()
                if choice not in ("1", "2"):
                    return 2
                opts.install = True
                opts.deps = opts.download = choice == "1"
        if opts.install:
            install(root, cfg, report, opts)
            report = inspect(root, cfg, False)
            if opts.verify and not report["wrong_models"]:
                report["model_check"] = "sha256"
        if opts.probe:
            probe(root, cfg, report)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        report["ready"] = False
        report["error"] = str(exc) if isinstance(exc, ValueError) else type(exc).__name__ + ". Check Python, pip, file access and the selected ComfyUI."
    if opts.json:
        print(json.dumps(report, ensure_ascii=False))
    elif report["ready"]:
        image.log("OK. Start-ActionPose.cmd 启动工作台。新增节点后请重启对应的 ComfyUI。")
    else:
        display(report)
        image.log("还有缺项，请查看 README。")
    return 0 if report["ready"] else 1 if "error" in report else 2


if __name__ == "__main__":
    sys.exit(main())
