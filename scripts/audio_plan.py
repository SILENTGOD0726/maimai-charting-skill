"""Find timing candidates and contrasting spans in a local song, without a chart."""
import argparse
import json
import math
import sys

MAX_SECONDS = 900
FPS = 100


def features(samples):
    import numpy as np
    from scipy.ndimage import median_filter
    from audio_review import RATE
    # Centre windows on the sample clock, preserving leading silence.
    frame, hop = 640, RATE // FPS
    frames = np.lib.stride_tricks.sliding_window_view(
        np.pad(samples, (frame//2, frame//2-1)), frame)[::hop]
    win = np.hanning(frame).astype("f")
    energy, changes = [], []
    prev = np.zeros((1, frame//2+1))
    for pos in range(0, len(frames), 2048):
        block = frames[pos:pos+2048]
        mag = np.abs(np.fft.rfft(block * win, axis=1))
        energy.append((block**2).mean(axis=1))
        log = np.log1p(mag)
        rise = np.maximum(0, np.diff(log, axis=0, prepend=prev))
        changes.append(rise[:, 2:11].mean(axis=1) + rise[:, 11:].mean(axis=1))
        prev = log[-1:]
    x = np.concatenate(changes)
    x = np.maximum(0, x - median_filter(x, size=21))
    return np.minimum(x, np.quantile(x, .995)), np.concatenate(energy)


def tempi(x):
    import numpy as np
    from scipy.signal import find_peaks
    # Interpolate between FFT bins and check faster subdivisions.
    n = max(131072, 1 << (len(x)*2-1).bit_length())
    spec = abs(np.fft.rfft((x-x.mean())*np.hanning(len(x)), n=n))
    grid = np.arange(60., 360.01, .01)
    bins = grid * n / (FPS * 60)
    axis = np.arange(len(spec))
    primary = np.interp(bins, axis, spec)
    # Repeated eighths and sixteenths can mask a quieter quarter-note pulse.
    twice = np.interp(2*bins, axis, spec)
    fourth = np.interp(4*bins, axis, spec)
    score = (primary + .65*twice + .30*fourth) * np.where(grid > 245, .46, 1.)
    floor = max(1e-12, np.median(primary))
    threshold = max(1e-10, score.max() * .23)
    idx = find_peaks(np.r_[0, score, 0], height=threshold)[0] - 1
    result = []
    for k in idx[np.argsort(-score[idx])]:
        bpm = round(float(grid[k]), 2)
        if any(abs(bpm - prev["bpm"]) < 2 for prev in result):
            continue
        strength = float(max(primary[k], .65*twice[k], .30*fourth[k]) / floor)
        if strength < 4:
            continue
        result.append(dict(bpm=bpm, contrast=round(strength, 2)))
        if len(result) == 4:
            break
    return result


def phase(x, bpm):
    import numpy as np
    from scipy.ndimage import gaussian_filter1d
    period = 60. / bpm
    n = round(period*1000)
    pos = np.rint(np.arange(len(x)) * (n / (FPS*period))).astype(int) % n
    hist = gaussian_filter1d(np.bincount(pos, weights=x, minlength=n), 18, mode="wrap")
    if hist.max() <= 1e-10:
        return None, 0.
    # Positive spectral change usually precedes the transient by about one hop.
    return (int(hist.argmax())*period/n + 1/FPS) % period, float(hist.max()/hist.mean())


def listening_pairs(x, energy, origin, beat):
    """Find non-overlapping 16-beat rhythmic returns for A/B listening, not section labels."""
    import numpy as np
    width = 16*beat
    duration = len(x)/FPS
    starts = np.arange(origin % width, duration, width/2)
    starts = starts[starts+width<=duration+1e-6]
    if len(starts)<2:
        return []
    patterns, valid, db = [], [], []
    for a in starts:
        edges = np.rint((a+np.arange(65)*beat/4)*FPS).astype(int)
        start,end = edges[0],edges[-1]
        # Place each onset in its nearest sixteenth, including the pickup tolerance.
        centres = np.clip(np.rint((a+(np.arange(65)-.5)*beat/4)*FPS).astype(int),0,len(x))
        v = np.array([x[i:j].max(initial=0) for i,j in zip(centres,centres[1:])])
        if np.count_nonzero(v>max(1e-6,v.max()*.25))<5:
            continue
        # A steady four-on-the-floor pulse alone is not a recurring motif.
        v = v.reshape(16,4)
        v = (v-v.mean(axis=0)).ravel()
        norm = np.linalg.norm(v)
        if norm<max(1e-6,float(x.max())*.35):
            continue
        patterns.append(v/norm)
        valid.append(float(a))
        db.append(10*math.log10(max(1e-12,float(energy[start:end].mean()))))
    if len(valid)<2:
        return []
    matrix = np.array(patterns)
    similarity = matrix@matrix.T
    options = []
    for i,j in zip(*np.where(np.triu(similarity,1)>=.65)):
        if valid[j]-valid[i]>=width-1e-6:
            options.append((float(similarity[i,j]),int(i),int(j)))
    result,used = [],[]
    for score,i,j in sorted(options,reverse=True):
        if any(abs(valid[k]-u)<width*.75 for u in used for k in (i,j)):
            continue
        used.extend([valid[i],valid[j]])
        result.append(dict(a_s=round(valid[i],6),b_s=round(valid[j],6),
            length_s=round(width,6),rhythm_similarity=round(score,3),level_change_db=round(db[j]-db[i],2)))
        if len(result)==4:
            break
    return result


def analyze(samples, bpm=None, anchor=None):
    import numpy as np
    from scipy.signal import find_peaks
    from audio_review import RATE
    duration = len(samples)/RATE
    if not 8 <= duration <= MAX_SECONDS:
        raise ValueError("use 8 to 900 seconds of audio; longer tracks are not truncated")
    if bpm is not None and not 30 <= bpm <= 360:
        raise ValueError("--bpm must be between 30 and 360")
    if anchor is not None and (bpm is None or not 0 <= anchor < duration):
        raise ValueError("--anchor needs --bpm and a beat inside the decoded file")
    x, energy = features(samples)
    peaks = find_peaks(x, distance=5, height=max(1e-5, float(x.mean())))[0]
    result = dict(duration_s=round(duration, 6), tempo_candidates=[], grid=None,
                  checkpoints=[], spans=[], listening_pairs=[], warnings=[])
    if len(peaks) < 8 or energy.max() < 1e-10:
        result["warnings"].append("insufficient_onsets")
        return result
    candidates = tempi(x)
    for candidate in candidates:
        origin,_=phase(x,candidate["bpm"])
        if origin is not None:
            candidate["anchor_s"]=round(origin,6)
    result["tempo_candidates"] = candidates
    if not candidates and bpm is None:
        result["warnings"].append("weak_periodicity")
        return result
    rate = bpm if bpm is not None else candidates[0]["bpm"]
    beat = 60 / rate
    estimated, ratio = phase(x, rate)
    if estimated is None:
        result["warnings"].append("insufficient_onsets")
        return result
    origin = anchor if anchor is not None else estimated
    result["grid"] = dict(bpm=rate, bpm_source="provided" if bpm is not None else "estimated",
                          anchor_s=round(origin, 6), anchor_source="provided" if anchor is not None else "phase",
                          beat_s=round(beat, 7), phase_contrast=round(ratio, 2),
                          half_bpm=rate/2, double_bpm=rate*2)
    if ratio < 1.4:
        result["warnings"].append("weak_beat_phase")
    for indices in np.array_split(np.arange(len(x)), 3):
        start, end = int(indices[0]), int(indices[-1])+1
        cut = x[start:end]
        local, strength = phase(cut, rate)
        delta = None
        if local is not None and strength >= 1.4 and np.count_nonzero(cut > x.mean()) >= 4:
            delta = round(((start/FPS + local-origin + beat/2) % beat - beat/2)*1000, 1)
        top = tempi(cut) if len(cut) >= FPS*8 and cut.max() > 1e-5 else []
        result["checkpoints"].append(dict(start_s=start/FPS, end_s=min(end/FPS,duration),
            local_bpm=top[0]["bpm"] if top else None, phase_delta_ms=delta,
            possible_offbeat=delta is not None and abs(abs(delta)-beat*500) < min(30, beat*100)))
    offsets = [row["phase_delta_ms"] for row in result["checkpoints"]]
    locals_ = [c["local_bpm"] for c in result["checkpoints"] if c["local_bpm"] is not None]
    if len(locals_) < 3:
        result["warnings"].append("insufficient_local_tempo")
    if any(min(abs(v/(rate*f)-1) for f in (.5, 1., 2.)) > .025 for v in locals_):
        result["warnings"].append("local_tempo_disagreement")
    if any(abs(v/rate-1) > .025 and min(abs(v/(rate*f)-1) for f in (.5, 2.)) <= .025
           for v in locals_):
        result["warnings"].append("verify_half_or_double_time")
    if any(c["possible_offbeat"] for c in result["checkpoints"]):
        result["warnings"].append("possible_offbeat_accent")
    if any(d is None or abs(d) > 45 for d in offsets):
        result["warnings"].append("check_alignment_or_tempo_changes")
    if "local_tempo_disagreement" not in result["warnings"]:
        result["listening_pairs"] = listening_pairs(x,energy,origin,beat)
    # Keep the pickup before an explicit anchor and the incomplete final group.
    step = beat*32
    first = origin % step
    edges = [0.] + [float(k) for k in np.arange(first, duration, step)
                     if k > .000001 and k < duration-.000001] + [duration]
    for a, b in zip(edges, edges[1:]):
        part = energy[round(a*FPS):round(b*FPS)]
        power = float(part.mean()) if len(part) else 0.
        inside = peaks[(peaks/FPS >= a) & (peaks/FPS < b)]
        strongest = sorted(inside, key=lambda k: -x[k])[:3]
        result["spans"].append(dict(start_s=round(a, 6), end_s=round(b, 6),
            rms_dbfs=round(10*math.log10(power), 2) if power else None,
            onset_count=len(inside), listen_s=sorted(float(k)/FPS for k in strongest)))
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("file")
    ap.add_argument("--bpm", type=float, help="use a known tempo, retaining measured candidates")
    ap.add_argument("--anchor", type=float, help="known beat in audio seconds, requires --bpm")
    args = ap.parse_args()
    try:
        from audio_review import decode_local
        samples = decode_local(args.file, 0, MAX_SECONDS+1)
        report = analyze(samples, args.bpm, args.anchor)
        print(json.dumps(report, indent=2, allow_nan=False))
        return 0 if report["grid"] else 1
    except (ImportError, OSError, ValueError) as exc:
        print(f"Audio plan incomplete: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
