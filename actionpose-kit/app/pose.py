"""ActionPose CLI.
  pose.py image <file> [--weight 1.3] [--family anima|wan|sdxl] [--two-people | --expect-people N]
  pose.py video <file> [--every 0.5] [--max-frames 16] [--family wan|anima|sdxl] [--two-people | --expect-people N]
  pose.py text  "侧躺撑头，一条腿抬起来" [--family anima|wan|sdxl]
  pose.py serve [--port PORT]
CLI results stay under local/out.
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import settings

OUT_ROOT = str(settings.OUT)


def new_out_dir(tag):
    d = os.path.join(OUT_ROOT, time.strftime("%Y%m%d-%H%M%S") + "-" + tag)
    os.makedirs(d, exist_ok=True)
    return d


def format_result(r):
    lines = [f"status: {r['status']}"]
    pos = r.get("action_prompt") or r.get("prompt")
    if pos:
        lines += ["", "POSITIVE:", pos, "", "NEGATIVE:", r["negative"]]
    elif r.get("negative"):
        lines += ["", "NEGATIVE:", r["negative"]]
    for f in r.get("failed", []):
        lines.append(f"FAILED (person {f['person']}): {f['reason']}")
    for w in r.get("warnings", []):
        lines.append(f"WARN: {w}")
    return "\n".join(lines)


def run_image(path, weight=1.3, out_dir=None, expect_people=None, family="anima"):
    import cv2
    import core
    img = cv2.imdecode(__import__("numpy").fromfile(path, dtype="uint8"), cv2.IMREAD_COLOR)
    if img is None:
        raise SystemExit(f"cannot read image: {path}")
    t = time.time()
    r, kps, scs = core.analyze_image(img, weight, expect_people=expect_people, family=family)
    r["elapsed_s"] = round(time.time() - t, 2)
    out_dir = out_dir or new_out_dir("image")
    prev = core.draw_preview(img, kps, scs)
    cv2.imencode(".png", prev)[1].tofile(os.path.join(out_dir, "skeleton.png"))
    with open(os.path.join(out_dir, "result.json"), "w", encoding="utf-8") as f:
        json.dump(r, f, ensure_ascii=False, indent=2)
    with open(os.path.join(out_dir, "prompt.txt"), "w", encoding="utf-8") as f:
        f.write(format_result(r))
    r["out_dir"] = out_dir
    return r


def run_video(path, every=0.5, max_frames=16, weight=1.3, expect_people=None, family="wan"):
    import cv2
    import core
    t = time.time()
    fl = core.analyze_video_first_last(path, weight=weight, expect_people=expect_people, family=family)
    r = core.analyze_video(path, every, max_frames, weight, expect_people=expect_people, family=family)
    r["elapsed_s"] = round(time.time() - t, 2)
    r["family"] = (family or "wan").lower()
    r["negative"] = fl["negative"]
    r["negative_base"] = fl["negative_base"]
    r["negative_pose_extra"] = fl["negative_pose_extra"]
    r["negative_family_extra"] = fl["negative_family_extra"]
    r["negative_matched_tags"] = fl["negative_matched_tags"]
    r["pose_tags"] = fl["pose_tags"]
    out_dir = new_out_dir("video")

    def _pack_ep(ep, img_name):
        if not ep:
            return None
        prev = core.draw_preview(ep["img_bgr"], ep["kps"], ep["scs"])
        cv2.imencode(".png", prev)[1].tofile(os.path.join(out_dir, img_name))
        return {
            "frame_idx": ep["frame_idx"],
            "t": ep["t"],
            "fallback_note": ep["fallback_note"],
            "status": ep["result"]["status"],
            "prompt": ep["result"].get("prompt"),
            "failed": ep["result"].get("failed", []),
            "warnings": ep["result"].get("warnings", []),
            "persons": ep["result"].get("persons", []),
        }

    r["first_last"] = {
        "status": fl["status"],
        "total_frames": fl["total_frames"],
        "duration_s": fl.get("duration_s", 0),
        "first": _pack_ep(fl["first"], "first_skeleton.png"),
        "last": _pack_ep(fl["last"], "last_skeleton.png"),
        "transition_prompt": fl["transition_prompt"],
        "failed": fl["failed"],
    }
    with open(os.path.join(out_dir, "result.json"), "w", encoding="utf-8") as f:
        json.dump(r, f, ensure_ascii=False, indent=2)

    lines = ["=== FIRST / LAST FRAME & TRANSITION ==="]
    f_ep = r["first_last"]["first"]
    l_ep = r["first_last"]["last"]
    lines.append(f"[FIRST {f_ep['t']}s] {f_ep['status']}" if f_ep else "[FIRST] missing")
    lines.append((f_ep["prompt"] if (f_ep and f_ep["prompt"]) else "  FAILED: " + "; ".join(x["reason"] for x in (f_ep["failed"] if f_ep else []))))
    lines.append(f"[LAST  {l_ep['t']}s] {l_ep['status']}" if l_ep else "[LAST] missing")
    lines.append((l_ep["prompt"] if (l_ep and l_ep["prompt"]) else "  FAILED: " + "; ".join(x["reason"] for x in (l_ep["failed"] if l_ep else []))))
    lines.append("")
    lines.append("TRANSITION (Wan):")
    lines.append(fl["transition_prompt"] or "  FAILED: " + "; ".join(x["reason"] for x in fl["failed"]))
    lines.append("")
    lines.append("NEGATIVE:")
    lines.append(fl["negative"])
    lines.append("")
    lines.append("=== TIMELINE MERGED ===")
    for m in r["merged"]:
        lines.append(f"[{m['t_start']}s - {m['t_end']}s] {m['status']}")
        lines.append(m["prompt"] or "  FAILED: " + "; ".join(x["reason"] for x in m["failed"]))
        lines.append("")
    with open(os.path.join(out_dir, "prompt.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    r["out_dir"] = out_dir
    return r


def main():
    ap = argparse.ArgumentParser(prog="pose")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("image"); a.add_argument("file"); a.add_argument("--weight", type=float, default=1.3)
    a.add_argument("--family", choices=["anima", "wan", "sdxl"], default="anima")
    a.add_argument("--two-people", action="store_true", help="Two-person mode: fail if fewer than 2 skeletons")
    a.add_argument("--expect-people", type=int, default=None, help="Expected number of people (>=2 enables multi-person refusal)")
    v = sub.add_parser("video"); v.add_argument("file"); v.add_argument("--every", type=float, default=0.5)
    v.add_argument("--max-frames", type=int, default=16); v.add_argument("--weight", type=float, default=1.3)
    v.add_argument("--family", choices=["wan", "anima", "sdxl"], default="wan")
    v.add_argument("--two-people", action="store_true", help="Two-person mode: fail if fewer than 2 skeletons")
    v.add_argument("--expect-people", type=int, default=None, help="Expected number of people")
    t = sub.add_parser("text"); t.add_argument("text"); t.add_argument("--weight", type=float, default=1.3)
    t.add_argument("--family", choices=["anima", "wan", "sdxl"], default="anima")
    s = sub.add_parser("serve"); s.add_argument("--port", type=int, default=settings.PORT)
    args = ap.parse_args()

    if args.cmd == "image":
        exp = args.expect_people or (2 if args.two_people else None)
        r = run_image(args.file, args.weight, expect_people=exp, family=args.family)
        print(format_result(r)); print(f"\n[{r['elapsed_s']}s] saved: {r['out_dir']}")
    elif args.cmd == "video":
        exp = args.expect_people or (2 if args.two_people else None)
        r = run_video(args.file, args.every, args.max_frames, args.weight, expect_people=exp, family=args.family)
        fl = r["first_last"]
        if fl["first"]:
            print(f"[FIRST {fl['first']['t']}s] {fl['first']['status']}: {fl['first']['prompt'] or 'FAILED'}")
        if fl["last"]:
            print(f"[LAST  {fl['last']['t']}s] {fl['last']['status']}: {fl['last']['prompt'] or 'FAILED'}")
        if fl["transition_prompt"]:
            print(f"[TRANSITION (Wan)]: {fl['transition_prompt']}\n")
        for m in r["merged"]:
            print(f"[{m['t_start']}s - {m['t_end']}s] {m['status']}")
            print(m["prompt"] or "  FAILED: " + "; ".join(x["reason"] for x in m["failed"]))
            print()
        print(f"[{r['elapsed_s']}s, {r['frames_sampled']} frames] saved: {r['out_dir']}")
    elif args.cmd == "text":
        import ollama_text
        r = ollama_text.text_to_prompt(args.text, args.weight, family=args.family)
        print(format_result(r))
    elif args.cmd == "serve":
        import web
        web.serve(args.port)


if __name__ == "__main__":
    main()
