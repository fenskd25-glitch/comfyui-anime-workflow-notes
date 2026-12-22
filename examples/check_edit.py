"""Measure RGB edits outside an allowed area. Requires Pillow. No files are written."""
import argparse
from PIL import Image, ImageChops


def measure(before, after, allowed, tolerance=0):
    """Allowed is an L mask. Any nonzero pixel permits a change at that position."""
    if before.size != after.size or before.size != allowed.size:
        raise ValueError("Inputs must share the same pixel grid. Do not auto-resize.")
    if not 0 <= tolerance <= 255:
        raise ValueError("Tolerance must be in the 0..255 range.")
    r, g, b = ImageChops.difference(before.convert("RGB"), after.convert("RGB")).split()
    largest = ImageChops.lighter(ImageChops.lighter(r, g), b)
    changed = largest.point(lambda x: 255 if x > tolerance else 0)
    forbidden = allowed.convert("L").point(lambda x: 255 if x == 0 else 0)
    outside = ImageChops.multiply(changed, forbidden)
    return changed.histogram()[255], outside.histogram()[255], outside.getbbox()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before")
    parser.add_argument("after")
    parser.add_argument("allowed", help="Grayscale mask. Black protects, white permits.")
    parser.add_argument("--tolerance", type=int, default=0, help="Maximum ignored RGB delta")
    args = parser.parse_args()
    with Image.open(args.before) as a, Image.open(args.after) as b, Image.open(args.allowed) as mask:
        total, leaked, box = measure(a, b, mask, args.tolerance)
    print(f"changed={total} outside={leaked} outside_bbox={box}")
    raise SystemExit(1 if leaked else 0)
