"""Optional geometry pass. Load only a trusted local MaiMuriDX source tree."""
import bisect
import math
import sys
from pathlib import Path

HZ = 360
RADII = (60, 90)  # in 1080 coordinates, comparison profiles, not judgement rules
EARLY = .025
LATE = .075 + 2 / 60 + .150


def load_model(directory):
    directory = directory.resolve()
    for name in ("core.py", "slides.py", "config.json"):
        if not (directory / name).is_file():
            raise ValueError(f"missing {name} under {directory}")
    for name in ("core", "slides", "svg"):
        mod = sys.modules.get(name)
        if mod and directory not in Path(mod.__file__).resolve().parents:
            raise ValueError(f"conflicting {name} module; use a fresh process")
    sys.path.insert(0, str(directory))
    try:
        import slides
        import core
        slides.init()
        return core, slides.SlideInfo
    finally:
        sys.path.pop(0)


def samples(slide, model, scale, edge):
    paths = [model.get(key).path for key in slide["parts"]]
    lengths = [path.length() * scale / edge for path in paths]
    times = slide["lengths"]
    if len(times) == 1:
        times = [times[0] * d / sum(lengths) for d in lengths]
    slide["radius_per_s"] = [d / t for d, t in zip(lengths, times)]
    start = slide["start"]
    for path, duration in zip(paths, times):
        steps = max(1, math.ceil(duration * HZ))
        if steps > 100000:
            raise ValueError("segment too long for geometry sampling")
        for j in range(steps + 1):
            yield start + duration * j / steps, path.point(j / steps)
        start += duration


def inspect_paths(events, directory):
    core, model = load_model(directory)
    targets = []
    tracks = []
    flags = []
    for p in events:
        if p["kind"] == "slide":
            if any("w" in key for key in p["parts"]):
                raise ValueError("fan geometry requires separate review")
            tracks.append(p)
        else:
            name = "A" + p["pad"] if p["pad"].isdigit() else p["pad"]
            targets.append((core.Pad[name], p))
    recent = []
    # A target's full HOLD interval matters, including holds that started earlier.
    for s in tracks:
        contacts = list(samples(s, model, core.MAIN_SCALE, core.DISTANCE_EDGE))
        times = [t for t, _ in contacts]
        recent = [r for r in recent if r[0]["end"] >= s["start"]]
        for other, prev_times, prev_points in recent:
            best = (math.inf, None)
            for t, point in contacts:
                if not prev_times[0] <= t <= prev_times[-1]:
                    continue
                j = bisect.bisect_left(prev_times, t)
                nearest = min((j, max(0, j-1)), key=lambda k: abs(t - prev_times[k]))
                best = min(best, (abs(point - prev_points[nearest][1]) / core.MAIN_SCALE, t))
            if best[0] <= 2 * max(RADII):
                flags.append(dict(code="path_pair", cells=[other["cell"], s["cell"]],
                                  notes=[other["note"], s["note"]], time=best[1], distance_px=best[0]))
        recent.append((s, times, contacts))
        for pad, p in targets:
            if p["start"] > s["end"] + LATE:
                break
            if p["end"] >= s["start"] - EARLY:
                lo = bisect.bisect_left(times, p["start"] - LATE)
                hi = bisect.bisect_right(times, p["end"] + EARLY)
                for radius in RADII:
                    touched = [t for t, point in contacts[lo:hi]
                               if abs(point - pad.vec) <= pad.radius + radius * core.MAIN_SCALE]
                    if not touched:
                        continue
                    launch = (p["kind"] in ("tap", "head") and p["pad"] == s["pad"]
                              and p["start"] == s["start"])
                    flags.append(dict(code="path_launch" if launch else "path_contact",
                                      time=p["start"], cells=[s["cell"], p["cell"]],
                                      notes=[s["note"], p["note"]], pad=pad.name, radius=radius,
                                      first_sample=touched[0], last_sample=touched[-1]))
    return flags
