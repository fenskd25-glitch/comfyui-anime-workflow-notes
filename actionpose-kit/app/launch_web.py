"""Open only the configured local ActionPose instance."""
import argparse
import json
import threading
import webbrowser
from http.server import ThreadingHTTPServer
from urllib import request

import settings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-browser", action="store_true")
    opts = parser.parse_args()
    url = f"http://localhost:{settings.PORT}"
    opener = request.build_opener(request.ProxyHandler({}))
    try:
        with opener.open(url + "/api/health", timeout=3) as response:
            ready = json.load(response).get("service") == "ActionPose"
    except (OSError, ValueError):
        ready = False
    if ready:
        print(f"ActionPose 已经运行，打开 {url}")
        if not opts.no_browser:
            webbrowser.open(url)
        return

    print("正在加载姿势识别模型，使用 CPU。", flush=True)
    import config_store
    import core
    import web
    settings.OUT.mkdir(parents=True, exist_ok=True)
    config_store.ensure_configs()
    core.get_engine()
    try:
        server = ThreadingHTTPServer(("localhost", settings.PORT), web.H)
    except OSError:
        raise SystemExit("端口被占用，请用安装程序的 --port 设置另一个本机端口。")
    print(f"ActionPose 已就绪，打开 {url}。按 Ctrl+C 停止。", flush=True)
    if not opts.no_browser:
        threading.Timer(.25, webbrowser.open, args=(url,)).start()
    with server:
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
