"""Optional, local-only evidence for choosing chart accents. No audio is written."""
from pathlib import Path
import math
import subprocess

try:
    import numpy as np
    from scipy.ndimage import median_filter
    from scipy.signal import find_peaks
except ImportError as exc:
    raise ImportError("--audio requires NumPy >= 1.20 and SciPy") from exc

RATE = 16000
FRAME = 1024
HOP = 80
MARGIN = 0.30
NEAR = .045
BANDS = {"low": (40, 250), "mid": (250, 2000), "high": (2000, 7600)}


def decode_local(path, origin, duration):
    """Decode a bounded span from a local file. Caller checks coverage."""
    path = Path(path).expanduser()
    if not path.is_file():
        raise ValueError("expected a local audio file")
    command = [
        "ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-xerror",
        "-protocol_whitelist", "file", "-format_whitelist", "mp3,flac,wav,ogg,mov,aac,aiff",
        "-i", str(path.resolve()), "-ss", f"{origin:.8f}", "-t", f"{duration:.8f}",
        "-map", "0:a:0", "-vn", "-ac", "1", "-ar", str(RATE), "-f", "f32le", "pipe:1",
    ]
    try:
        proc = subprocess.run(command, capture_output=True, timeout=60)
    except FileNotFoundError as exc:
        raise ValueError("--audio needs ffmpeg on PATH") from exc
    except subprocess.TimeoutExpired as exc:
        raise ValueError("audio decoding timed out") from exc
    if proc.returncode:
        raise ValueError("ffmpeg could not decode the local audio: " +
                         proc.stderr.decode("utf-8", errors="replace")[-300:])
    samples = np.frombuffer(proc.stdout, dtype="<f4")
    if not np.isfinite(samples).all():
        raise ValueError("non-finite audio data")
    return samples


def decode(path, start, end):
    """Read a short crop plus real context, using decoded file time, never chart-relative time."""
    if not 0 <= start < end or not .1 <= round(end - start, 8) <= 60:
        raise ValueError("audio requires a non-negative 0.1 to 60 second window")
    origin = max(0., start - MARGIN)
    samples = decode_local(path, origin, end + MARGIN - origin)
    if len(samples) < round((end - origin) * RATE):
        raise ValueError("window extends beyond decoded audio")
    return samples, origin


def evidence(samples, origin):
    """Median-filter masks separate sustained and impulsive structure, not instruments."""
    frames = np.lib.stride_tricks.sliding_window_view(samples, FRAME)[::HOP]
    spec = np.abs(np.fft.rfft(frames * np.hanning(FRAME).astype("f"), axis=1)).astype("f")
    spec /= FRAME / 2
    times = origin + (np.arange(len(spec)) * HOP + FRAME / 2) / RATE
    horizontal = median_filter(spec, size=(31, 1), mode="nearest")
    vertical = median_filter(spec, size=(1, 17), mode="nearest")
    total = horizontal**2 + vertical**2
    percussive = np.divide(vertical**2, total, out=np.zeros_like(total), where=total > 0)
    freq = np.fft.rfftfreq(FRAME, 1 / RATE)
    bands = {name: (freq >= lo) & (freq < hi) for name, (lo, hi) in BANDS.items()}
    power = spec**2
    energy = {name: power[:, mask].sum(axis=1) for name, mask in bands.items()}
    flux = np.maximum(np.diff(np.log1p(1000 * spec), axis=0), 0)
    rises = {name: flux[:, mask].mean(axis=1) for name, mask in bands.items()}
    novelty = np.stack(list(rises.values())).mean(axis=0)
    # Use local contrast, then reject almost silent numerical ripples.
    contrast = np.maximum(0, novelty - median_filter(novelty, size=31, mode="nearest"))
    peaks = find_peaks(contrast, height=max(1e-4, np.percentile(contrast, 75)), distance=10)[0]
    moments = []
    for k in peaks:
        if power[k+1].sum() < 1e-10:
            continue
        moments.append(dict(time=round(float((times[k] + times[k+1]) / 2), 6),
                            band=max(rises, key=lambda name: rises[name][k]),
                            strength=round(float(contrast[k]), 6)))
    return times, energy, (power * percussive).sum(axis=1), power.sum(axis=1), moments


def describe_window(path, bounds, events, cues):
    start, end = bounds
    samples, origin = decode(path, start, end)
    times, energy, percussive, total, peaks = evidence(samples, origin)
    inside = (times >= start) & (times < end)
    if not np.any(inside):
        raise ValueError("no complete analysis frames in requested window")
    power = float(total[inside].sum())
    band_power = {k: float(v[inside].sum()) for k, v in energy.items()}
    band_sum = sum(band_power.values())
    lo, hi = (round((t-origin)*RATE) for t in (start, end))
    rms = float(np.sqrt(np.mean(samples[lo:hi].astype(float)**2)))
    # Context frames can extend into neighbouring sound even when the selected cut is silent.
    valid = power > 1e-10 and rms > 1e-6
    if not valid:
        peaks = []
    times_in_chart = []
    for p in events:
        times_in_chart.append((p["start"], "launch" if p["kind"] == "slide" else p["kind"], p))
        if p["kind"] in ("slide", "hold"):
            times_in_chart.append((p["end"], "tail" if p["kind"] == "slide" else "release", p))
    ranked = sorted((p for p in peaks if start <= p["time"] < end),
                    key=lambda p: p["strength"], reverse=True)
    highlights = []
    for peak in ranked[:8]:
        t = peak["time"]
        nearby = [dict(action=kind, cell=p["cell"], hand=p["hand"], delta_ms=round((at-t)*1000, 2))
                  for at, kind, p in times_in_chart if abs(at-t) <= NEAR + 1e-9]
        continuing = [p["cell"] for p in events if p["start"] < t < p["end"]]
        highlights.append(dict(**peak, nearby=nearby, continuing_cells=continuing))
    cue_peaks = []
    for t in cues or []:
        if start <= t < end:
            nearest = min(peaks, key=lambda p: abs(p["time"]-t), default=None)
            if nearest is not None and abs(nearest["time"]-t) <= NEAR + 1e-9:
                cue_peaks.append(dict(cue=t, peak=nearest,
                                      peak_minus_cue_ms=round(1000*(nearest["time"]-t), 2)))
            else:
                cue_peaks.append(dict(cue=t, peak=None, peak_minus_cue_ms=None))
    share = min(1., float(percussive[inside].sum()) / power) if valid else None
    return dict(start=start, end=end, usable_signal=valid, rms_dbfs=round(20*math.log10(rms), 2) if rms else None,
                band_power_share={k: round(v / band_sum, 4) for k, v in band_power.items()}
                if valid and band_sum > 0 else None,
                percussive_share=round(share, 4) if valid else None,
                sustained_share=round(1-share, 4) if valid else None,
                peak_count=len(ranked), highlights=highlights, cue_peaks=cue_peaks)


def inspect_audio(path, report, cues):
    if "window" not in report:
        raise ValueError("--audio requires --window START END in audio seconds")
    windows = [(report[name]["start"], report[name]["end"])
               for name in ("window", "second_window") if name in report]
    return dict(rate_hz=RATE, frame_ms=FRAME*1000/RATE, hop_ms=HOP*1000/RATE,
                near_ms=NEAR*1000, bands_hz=BANDS,
                outside_window_cues=[t for t in cues or [] if not any(a <= t < b for a,b in windows)],
                windows=[describe_window(path, w, report["events"], cues) for w in windows])
