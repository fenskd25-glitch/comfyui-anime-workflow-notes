"""Calculate a cut in the output time base. All counts are post-conversion."""
from fractions import Fraction


def timings(a_frames, b_frames, fps, *, inserted=0, overlap=0):
    """Separate an inserted bridge from a crossfade. Use strings for rational fps."""
    if inserted and overlap:
        raise ValueError("Choose an insertion or an overlap for one cut.")
    if min(a_frames, b_frames, inserted, overlap) < 0 or overlap > min(a_frames, b_frames):
        raise ValueError("Invalid frame counts.")
    rate = Fraction(fps)
    if rate <= 0:
        raise ValueError("Use a positive output frame rate.")
    b_start = a_frames + inserted - overlap
    return b_start / rate, (b_start + b_frames) / rate


if __name__ == "__main__":
    # Two 77-frame clips at 16 fps. The bridge includes two duplicate endpoints.
    for mode, cut in [("cut", {}), ("bridge", {"inserted": 25 - 2}),
                      ("crossfade", {"overlap": 8})]:
        start, end = timings(77, 77, 16, **cut)
        print(f"{mode:10} B starts {float(start):.4f}s   total {float(end):.4f}s")
    # Output frame count held constant here to isolate the fps effect.
    for rate in (16, 24, "24000/1001"):
        delay = 23 / Fraction(rate)
        print(f"23 frames at {rate} fps = {float(delay):.6f}s")
