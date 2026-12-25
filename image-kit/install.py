"""Install the Anima image kit into an existing ComfyUI. Check-only by default."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time
import urllib.request
import zipfile

HERE = Path(__file__).resolve().parent
MANIFEST = json.loads((HERE / "models.json").read_text(encoding="utf-8"))
NODES = (
    "anima_character_mask.py",
    "ComfyUI-AnimaWardrobe/__init__.py",
    "ComfyUI-AnimaWardrobe/design.py",
    "ComfyUI-AnimaWardrobe/recognize.py",
    "ComfyUI-AnimaWardrobe/regions.py",
    "ComfyUI-AnimaWardrobe/web/wardrobe.js",
)
FLOWS = ("06-Anima-Text-to-Image.json", "09-Anima-Image-to-Image.json")
EXTRAS = {"onnxruntime": "onnxruntime>=1.18"}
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


def files():
    for path in NODES:
        yield HERE / "custom_nodes" / path, "custom_nodes/" + path
    for name in FLOWS:
        yield HERE / "workflows" / name, "user/default/workflows/AnimaKit/" + name


def missing_modules(python):
    check = (
        "from importlib.util import find_spec; import json; "
        "print(json.dumps([s for s in ('torch','numpy','scipy','PIL','onnxruntime') "
        "if find_spec(s) is None]))"
    )
    return json.loads(subprocess.check_output([python, "-c", check], text=True))


def valid(path, size, expected):
    return path.is_file() and path.stat().st_size == size and digest(path) == expected


def fetch(item, dest):
    """Resume a pinned asset, verify the bytes and publish only the complete file."""
    total = item.get("archive_size", item["size"])
    expected = item.get("archive_sha256", item["sha256"])
    url = item["url"]
    if not url.startswith("https://huggingface.co/"):
        raise ValueError("Unexpected model host. Use the published manifest.")
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".animakit.part")
    for attempt in range(3):
        offset = part.stat().st_size if part.is_file() else 0
        if offset == total and valid(part, total, expected):
            break
        if offset >= total:
            offset = 0
        log(f"Download {item['path']}  {offset / BLOCK:.1f} / {total / BLOCK:.1f} MiB")
        headers = {"User-Agent": "AnimaImageKit/1", "Accept-Encoding": "identity"}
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

    if "member" in item:
        unpacked = dest.with_name(dest.name + ".animakit.unpacked")
        with zipfile.ZipFile(part) as archive:
            members = [i for i in archive.infolist()
                       if i.filename.split("/")[-1] == item["member"] and i.file_size == item["size"]]
            if len(members) != 1:
                raise ValueError("Expected one matching ONNX file in the pose archive.")
            with archive.open(members[0]) as source, unpacked.open("wb") as target:
                shutil.copyfileobj(source, target, BLOCK)
        if not valid(unpacked, item["size"], item["sha256"]):
            raise ValueError("Pose model SHA-256 mismatch.")
        part.unlink()
        part = unpacked
    if dest.exists():
        raise ValueError("A model already exists at " + item["path"] + ". Check it before retrying.")
    part.replace(dest)


def inspect(root, python, verify):
    missing, conflicts, needed, bad = [], [], [], []
    for source, rel in files():
        if not source.is_file():
            raise ValueError("Incomplete kit. Extract the entire archive.")
        dest = root / rel
        if not dest.exists():
            missing.append(rel)
        elif not dest.is_file() or dest.read_bytes().replace(b"\r\n", b"\n") != source.read_bytes().replace(b"\r\n", b"\n"):
            conflicts.append(rel)
    for item in MANIFEST:
        file = root / "models" / item["path"]
        if not file.exists():
            needed.append(item)
        elif (not file.is_file() or file.stat().st_size != item["size"] or
              (verify and digest(file) != item["sha256"])):
            bad.append(item["path"])
    packages = missing_modules(python)
    return {
        "ready": not any((missing, conflicts, needed, bad, packages)),
        "missing_files": missing, "conflicts": conflicts, "missing_packages": packages,
        "missing_models": [item["path"] for item in needed], "wrong_models": bad,
        "download_bytes": sum(item.get("archive_size", item["size"]) for item in needed),
        "model_check": "sha256" if verify else "size",
    }


def install(root, python, plan, deps, download):
    if plan["conflicts"] or plan["wrong_models"]:
        raise ValueError("Existing files differ. Review conflicts and wrong_models first. No files replaced.")
    if deps:
        missing = plan["missing_packages"]
        if any(m not in EXTRAS for m in missing):
            raise ValueError("Select the working ComfyUI Python with --python before installing extras.")
        if missing:
            subprocess.run([python, "-m", "pip", "install", *[EXTRAS[m] for m in missing]],
                           stdout=sys.stderr, check=True)
    if download:
        for item in MANIFEST:
            if item["path"] in plan["missing_models"]:
                fetch(item, root / "models" / item["path"])
    for source, rel in files():
        if rel in plan["missing_files"]:
            dest = root / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("xb") as handle:
                handle.write(source.read_bytes())


def probe(port):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(f"http://localhost:{port}/object_info", timeout=30) as response:
        known = json.load(response)
    types = {n["type"] for file in FLOWS
             for n in json.loads((HERE / "workflows" / file).read_text(encoding="utf-8"))["nodes"]
             if n["type"] != "MarkdownNote"}
    return sorted(types - known.keys())


def display(report):
    for name, value in report.items():
        if name == "ready" or not value:
            continue
        if isinstance(value, list):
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
    parser.add_argument("--deps", action="store_true", help="Install missing CPU ONNX Runtime")
    parser.add_argument("--download", action="store_true", help="Download missing models listed in models.json")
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
        plan = inspect(root, python, opts.verify)
        report = plan.copy()
        if opts.wizard:
            log("ComfyUI  " + str(root))
            log("Python   " + python)
            display(plan)
            if not plan["ready"]:
                log("\n1  完整安装 / Full setup. Missing models from Hugging Face and ONNX Runtime via pip.")
                log("   先阅读 README 里的上游许可，Anima 和 UltraSharp 有非商用条款。")
                log("2  仅复制节点和工作流 / Files only. No downloads.")
                choice = input("选择 1 或 2，其他键退出 / Choose 1, 2 or Enter to exit: ").strip()
                if choice not in ("1", "2"):
                    return 2
                opts.install = True
                opts.deps = opts.download = choice == "1"
        if opts.install and not plan["ready"]:
            install(root, python, plan, opts.deps, opts.download)
            report = inspect(root, python, opts.verify)
        if opts.probe:
            report["missing_nodes"] = probe(opts.probe)
            report["ready"] = report["ready"] and not report["missing_nodes"]
    except (OSError, ValueError, subprocess.CalledProcessError, zipfile.BadZipFile) as exc:
        report["ready"] = False
        report["error"] = str(exc) if isinstance(exc, ValueError) else type(exc).__name__ + ". Check ComfyUI, Python and file access."
    if opts.json:
        print(json.dumps(report, ensure_ascii=False))
    else:
        display(report)
        if report["ready"]:
            log("OK. Restart ComfyUI after installing. Open Workflows > AnimaKit and start with 06.")
        else:
            log("Setup incomplete. See the list above and README.md.")
    return 0 if report["ready"] else 1 if "error" in report else 2


if __name__ == "__main__":
    sys.exit(main())
