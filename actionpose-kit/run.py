"""Run the browser workbench, or use the optional ActionPose CLI."""
import os
from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent / "app"))
os.environ.setdefault("OPENCV_OPENCL_RUNTIME", "disabled")

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] in {"image", "video", "text", "serve"}:
        import pose
        pose.main()
    else:
        import launch_web
        launch_web.main()
