"""Turn a few WD14 scores into a suggestion for a single confirmed subject."""

# Rounded scores from one desk-writing illustration. Replace with your own.
SAMPLE = {
    "chair": 0.595,
    "desk": 0.527,
    "table": 0.451,
    "pen": 0.715,
    "holding_pen": 0.770,
    "writing": 0.715,
    "paper": 0.245,
    "profile": 0.004,
    "looking_down": 0.512,
}


def suggest(scores, *, chair_in_pose=False, people=1, pose_ok=True, threshold=0.35):
    """Only propose props and actions. Head direction comes from a separate check."""
    if people != 1 or not pose_ok:
        return ""
    hits = {tag for tag, value in scores.items() if value > threshold}
    parts = []
    held = "holding_pen" in hits
    writing = "writing" in hits
    surface = next((word for word in ("desk", "table") if word in hits), None)

    if writing:
        phrase = "holding a pen and writing" if held else "writing"
        parts.append(phrase + (f" at a {surface}" if surface else ""))
    else:
        if held:
            parts.append("holding a pen")
        if surface:
            parts.append(surface)

    if "chair" in hits and not chair_in_pose:
        parts.append("chair")
    if "pen" in hits and not held:
        parts.append("pen")
    if "paper" in hits:
        parts.append("paper")
    return ", ".join(parts)


if __name__ == "__main__":
    print("Writing sample:", suggest(SAMPLE, chair_in_pose=True))
    print("Pen only:", suggest({"pen": 0.91}))
    print("Two people:", suggest(SAMPLE, people=2) or "(skip)")
