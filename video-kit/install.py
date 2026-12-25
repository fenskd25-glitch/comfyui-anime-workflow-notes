"""Install the Wan video kit into an existing ComfyUI. Check-only by default."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import time
import urllib.request
import zipfile

HERE = Path(__file__).resolve().parent
MANIFEST = json.loads((HERE / "models.json").read_text(encoding="utf-8"))
NODES = (
    "ComfyUI-AnimeVideo/__init__.py",
    "ComfyUI-AnimeVideo/common.py",
    "ComfyUI-AnimeVideo/shots.py",
    "ComfyUI-AnimeVideo/stitch.py",
    "ComfyUI-AnimeVideo/lite.py",
    "ComfyUI-AnimeLipSync/__init__.py",
    "ComfyUI-AnimeLipSync/anime_lipsync_node.py",
)
FULL = ("08-Wan-Image-to-Video.json", "10-Wan-Video-Join.json")
LITE = ("08-Lite-Dub-and-Lip-Sync.json", "10-Lite-Cut-and-Fade.json")
BASE = ("torch", "numpy", "scipy", "PIL", "av")
EXTRAS = {"onnxruntime": "onnxruntime>=1.18", "gguf": "gguf>=0.13.0",
          "sentencepiece": "sentencepiece", "google.protobuf": "protobuf"}
GGUF_REV = "6ea2651e7df66d7585f6ffee804b20e92fb38b8a"
GGUF_SHA = "aad273a0b774684285b4496f6edff7e2293bd29d71ef89926d6861bfdf4947ac"
GGUF_DIR = "custom_nodes/ComfyUI-GGUF"
BLOCK = 1024 * 1024


def log(message):
    print(message, file=sys.stderr, flush=True)


def digest(file):
    sha = hashlib.sha256()
    with file.open("rb") as stream:
        for buf in iter(lambda: stream.read(4 * BLOCK), b""):
            sha.update(buf)
    return sha.hexdigest()


def locate(folder):
    roots = [Path(folder).expanduser()] if folder else [HERE, HERE.parent, Path.cwd()]
    for root in roots:
        for candidate in (root / "ComfyUI", root):
            if (candidate / "custom_nodes").is_dir() and (
                    (candidate / "main.py").is_file() or (candidate / "models").is_dir()):
                return candidate.resolve()
    raise ValueError("ComfyUI not found. Pass --comfy with the portable folder or the folder containing custom_nodes.")


def python_for(root, supplied):
    if supplied:
        # Keep venv symlinks intact on POSIX so pip targets ComfyUI's environment.
        return str(Path(supplied).expanduser().absolute())
    for path in (root.parent / "python_embeded/python.exe",
                 root / ".venv/Scripts/python.exe", root / "venv/Scripts/python.exe",
                 root / ".venv/bin/python", root / "venv/bin/python"):
        if path.is_file():
            return str(path)
    return sys.executable


def files(lite):
    for path in NODES:
        yield HERE / "custom_nodes" / path, "custom_nodes/" + path
    for name in (LITE if lite else FULL):
        yield HERE / "workflows" / name, "user/default/workflows/WanVideoKit/" + name


def missing_modules(python, lite):
    names = BASE + (("onnxruntime",) if lite else tuple(EXTRAS))
    check = """
import importlib.util, json, sys
from importlib.metadata import version

def present(name):
    try:
        if importlib.util.find_spec(name) is None:
            return False
        if name == "gguf":
            return tuple(map(int, version(name).split(".")[:2])) >= (0, 13)
        return True
    except ModuleNotFoundError:
        return False

print(json.dumps([name for name in sys.argv[1:] if not present(name)]))
"""
    return json.loads(subprocess.check_output([python, "-s", "-c", check, *names], text=True))


def has_gguf(root):
    for folder in (root / "custom_nodes").iterdir():
        if "gguf" not in folder.name.lower() or folder.name.endswith(".disabled"):
            continue
        node_file = folder / "nodes.py"
        if node_file.is_file() and (folder / "__init__.py").is_file():
            code = node_file.read_text(encoding="utf-8")
            if "UnetLoaderGGUF" in code and "CLIPLoaderGGUF" in code:
                return True
    return False


def add_gguf(root):
    url = "https://codeload.github.com/city96/ComfyUI-GGUF/zip/" + GGUF_REV
    log("Installing city96/ComfyUI-GGUF")
    with urllib.request.urlopen(url, timeout=60) as response:
        data = response.read()
    if hashlib.sha256(data).hexdigest() != GGUF_SHA:
        raise ValueError("GGUF archive SHA-256 mismatch. Check the upstream revision in README.md.")
    folder = root / GGUF_DIR
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        folder.mkdir()
        for file in ("LICENSE", "README.md", "requirements.txt", "pyproject.toml",
                     "dequant.py", "loader.py", "nodes.py", "ops.py", "__init__.py"):
            (folder / file).write_bytes(archive.read("ComfyUI-GGUF-" + GGUF_REV + "/" + file))


def model_path(root, rel):
    file = root / rel
    if not file.exists():
        aliases = {"models/unet": "diffusion_models", "models/text_encoders": "clip"}
        alt = aliases.get(Path(rel).parent.as_posix())
        if alt and (root / "models" / alt / file.name).is_file():
            return root / "models" / alt / file.name
    return file


def valid(path, size, expected):
    return path.is_file() and path.stat().st_size == size and digest(path) == expected


def fetch(item, dest):
    """Resume a pinned asset, verify the bytes and publish only the complete file."""
    total = item["size"]
    expected = item["sha256"]
    url = item["url"]
    if not url.startswith("https://huggingface.co/"):
        raise ValueError("Unexpected model host. Use the published manifest.")
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".wanvideokit.part")
    for attempt in range(3):
        offset = part.stat().st_size if part.is_file() else 0
        if offset == total and valid(part, total, expected):
            break
        if offset >= total:
            offset = 0
        log(f"Download {item['path']}  {offset / BLOCK:.1f} / {total / BLOCK:.1f} MiB")
        headers = {"User-Agent": "WanVideoKit/1", "Accept-Encoding": "identity"}
        if offset:
            headers["Range"] = f"bytes={offset}-"
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=90) as response:
                if response.status != 206:
                    offset = 0
                elif not response.headers.get("Content-Range", "").startswith(f"bytes {offset}-"):
                    raise ValueError("Unexpected download offset. Check your connection.")
                with part.open("ab" if offset else "wb") as target:
                    position = offset
                    for block in iter(lambda: response.read(BLOCK), b""):
                        target.write(block)
                        position += len(block)
                        if position // (128 * BLOCK) > (position - len(block)) // (128 * BLOCK):
                            log(f"  {position // BLOCK} / {total // BLOCK} MiB")
            if valid(part, total, expected):
                break
        except OSError as exc:
            if attempt == 2:
                raise ValueError("Download failed for " + item["path"] +
                                 ". Retry or install the pinned model manually.") from exc
        time.sleep(1 + attempt)
    else:
        raise ValueError("Download size or SHA-256 mismatch for " + item["path"])

    if dest.exists():
        raise ValueError("A model already exists at " + item["path"] + ". Check it before retrying.")
    part.replace(dest)


def inspect(root, python, verify, lite):
    missing, conflicts, needed, bad = [], [], [], []
    for source, rel in files(lite):
        if not source.is_file():
            raise ValueError("Incomplete kit. Extract the entire archive.")
        dest = root / rel
        if not dest.exists():
            missing.append(rel)
        elif not dest.is_file() or dest.read_bytes().replace(b"\r\n", b"\n") != source.read_bytes().replace(b"\r\n", b"\n"):
            conflicts.append(rel)
    for item in MANIFEST:
        if lite and item["path"].startswith("models/"):
            continue
        file = model_path(root, item["path"])
        if not file.exists():
            needed.append(item)
        elif (not file.is_file() or file.stat().st_size != item["size"] or
              (verify and digest(file) != item["sha256"])):
            bad.append(item["path"])
    packages = missing_modules(python, lite)
    gguf = not lite and not has_gguf(root)
    if gguf and (root / GGUF_DIR).exists():
        conflicts.append(GGUF_DIR)
    return {
        "ready": not any((missing, conflicts, needed, bad, packages, gguf)),
        "edition": "lite" if lite else "full", "missing_gguf": gguf,
        "missing_files": missing, "conflicts": conflicts, "missing_packages": packages,
        "missing_models": [item["path"] for item in needed], "wrong_models": bad,
        "download_bytes": sum(item["size"] for item in needed),
        "model_check": "sha256" if verify else "size",
    }


def install(root, python, plan, deps, download, lite):
    if plan["conflicts"] or plan["wrong_models"]:
        raise ValueError("Existing files differ. Review conflicts and wrong_models first. No files replaced.")
    if deps:
        missing = plan["missing_packages"]
        if any(m not in EXTRAS for m in missing):
            raise ValueError("Select the working ComfyUI Python with --python before installing extras.")
        if missing:
            subprocess.run([python, "-m", "pip", "install", *[EXTRAS[m] for m in missing]],
                           stdout=sys.stderr, check=True)
        if plan["missing_gguf"]:
            add_gguf(root)
    if download:
        for item in MANIFEST:
            if item["path"] in plan["missing_models"]:
                fetch(item, root / item["path"])
    for source, rel in files(lite):
        if rel in plan["missing_files"]:
            dest = root / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("xb") as handle:
                handle.write(source.read_bytes())


def probe(port, lite):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(f"http://localhost:{port}/object_info", timeout=30) as response:
        known = json.load(response)
    types = {n["type"] for file in (LITE if lite else FULL)
             for n in json.loads((HERE / "workflows" / file).read_text(encoding="utf-8"))["nodes"]
             if n["type"] != "MarkdownNote"}
    types.add("AnimeAudioLipSync")
    return sorted(types - known.keys())


def display(report):
    for name, value in report.items():
        if name == "ready" or not value:
            continue
        if name == "missing_gguf":
            log("Missing custom node: city96/ComfyUI-GGUF")
        elif isinstance(value, list):
            log(name + "\n  " + "\n  ".join(value))
        elif name == "download_bytes":
            log(f"Missing downloads  {value / 1e9:.2f} GB")
        else:
            log(str(value))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--comfy", help="ComfyUI root or portable parent")
    parser.add_argument("--python", help="ComfyUI Python executable, if not auto-detected")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="Inspect only (default)")
    mode.add_argument("--install", action="store_true", help="Install missing workflow and node files")
    mode.add_argument("--wizard", action="store_true", help="Interactive setup")
    parser.add_argument("--deps", action="store_true", help="Install missing Python extras and the GGUF extension for full mode")
    parser.add_argument("--download", action="store_true", help="Download missing models listed in models.json")
    parser.add_argument("--lite", action="store_true", help="Dubbing, lip sync, cuts and fades without Wan")
    parser.add_argument("--verify", action="store_true", help="Hash existing models too")
    parser.add_argument("--probe", type=int, metavar="PORT", help="Check registered nodes on a running local ComfyUI")
    parser.add_argument("--json", action="store_true", help="Print one JSON report on stdout")
    opts = parser.parse_args()
    if (opts.download or opts.deps) and not opts.install:
        parser.error("--download and --deps require --install")
    report = {"ready": False}
    try:
        root = locate(opts.comfy)
        python = python_for(root, opts.python)
        if opts.wizard:
            log("ComfyUI  " + str(root))
            log("Python   " + python)
            log("\n1  完整版 / Full    图生视频、续写、配音、口型、拼接、叠化及 AI 过渡")
            log("2  轻量版 / Lite    已有视频配音、口型、直接拼接及叠化")
            choice = input("选择版本 / Edition 1 or 2, Enter to exit: ").strip()
            if choice not in ("1", "2"):
                return 2
            opts.lite = choice == "2"
        plan = inspect(root, python, opts.verify, opts.lite)
        report = plan.copy()
        if opts.wizard and not plan["ready"]:
            display(plan)
            log("\n请先查看 README 中的模型和节点许可。下载量仅含缺少的模型。")
            log("1  补齐缺项 / Setup    安装缺少的依赖、节点与模型，来源见 README")
            log("2  仅复制文件 / Files only    不联网，缺项需自行补齐")
            choice = input("选择安装方式 / Action 1 or 2, Enter to exit: ").strip()
            if choice not in ("1", "2"):
                return 2
            opts.install = True
            opts.deps = opts.download = choice == "1"
        if opts.install and not plan["ready"]:
            install(root, python, plan, opts.deps, opts.download, opts.lite)
            report = inspect(root, python, opts.verify, opts.lite)
        if opts.probe:
            report["missing_nodes"] = probe(opts.probe, opts.lite)
            report["ready"] = report["ready"] and not report["missing_nodes"]
    except (OSError, ValueError, subprocess.CalledProcessError, zipfile.BadZipFile) as exc:
        report["ready"] = False
        report["error"] = str(exc) if isinstance(exc, ValueError) else type(exc).__name__ + ". Check ComfyUI, Python and file access."
    if opts.json:
        print(json.dumps(report, ensure_ascii=False))
    else:
        display(report)
        if report["ready"]:
            log("OK. Restart ComfyUI after installing. Open Workflows > WanVideoKit and choose 08 or 10.")
        else:
            log("Setup incomplete. See the list above and README.md.")
    return 0 if report["ready"] else 1 if "error" in report else 2


if __name__ == "__main__":
    sys.exit(main())
