"""Match explicitly supplied, local practice notes to review contexts. No writes."""
import json
from collections import defaultdict

CODES = {"duplicate_tap", "impossible_transfer", "fan_manual", "path_pair", "path_launch", "path_contact", "cut_by_E", "no_tail_margin",
         "zero_transfer", "hold_tail_contact", "repeat_or_overlap", "launch_contact", "task_pressure",
         "hand_overlap", "near_tail", "short_transfer"}
STATUSES = {"pending", "retested", "rejected"}


def load_lessons(path):
    if not path.is_file() or path.stat().st_size > 256_000:
        raise ValueError("use a local lessons JSON up to 256000 bytes")
    return validate_lessons(json.loads(path.read_text(encoding="utf-8-sig")))


def validate_lessons(data):
    if not isinstance(data, list) or len(data) > 100:
        raise ValueError("lessons must be an array of up to 100 records")
    ids = set()
    for item in data:
        keys = {"id", "status", "trigger", "check", "evidence"}
        if not isinstance(item, dict) or set(item) != keys:
            raise ValueError("each lesson requires id, status, trigger, check and evidence only")
        if not all(isinstance(v, str) and v.strip() and len(v) <= 500 for v in item.values()):
            raise ValueError("lesson fields need non-empty text of at most 500 characters")
        if item["id"] in ids or item["status"] not in STATUSES:
            raise ValueError("duplicate lesson id or unknown status")
        ids.add(item["id"])
        if item["trigger"] not in CODES | {"run_into_pair", "slide_into_pair"}:
            raise ValueError("unknown lesson trigger")
    return data


def contexts(report):
    """Find actual task exits, including cases with no script warning."""
    groups = defaultdict(list)
    slides = []
    for p in report["events"]:
        if p["kind"] == "slide":
            slides.append(p)
        else:
            groups[p["start"]].append(p)
    tail = sorted(slides, key=lambda p: p["end"])
    j = 0
    run = []
    for t, hits in sorted(groups.items()):
        while j < len(tail) and tail[j]["end"] < t - 1.000001:
            j += 1
        if len(hits) == 2:
            target = [p["pad"] for p in hits]
            if len(run) >= 4 and t-run[-1]["start"] <= 1.000001:
                yield "run_into_pair", dict(time=t, cells=[run[0]["cell"], hits[0]["cell"]],
                    taps=len(run), last_pad=run[-1]["pad"], target=target,
                    gap_s=round(t-run[-1]["start"], 6))
            k = j
            while k < len(tail) and tail[k]["end"] <= t + 1e-8:
                p = tail[k]
                yield "slide_into_pair", dict(time=t, cells=[p["cell"], hits[0]["cell"]],
                    last_pad=p["target"], target=target, gap_s=round(t-p["end"], 6))
                k += 1
        if len(hits) == 1 and hits[0]["kind"] == "tap":
            if run and t - run[-1]["start"] > .250001:
                run = []
            if len(run) >= 2:
                previous_gap = run[-1]["start"] - run[-2]["start"]
                if abs(t - run[-1]["start"] - previous_gap) > .001001:
                    run = run[-1:]
            run.append(hits[0])
        else:
            run = []


def match_lessons(report, path):
    return match_rows(report, load_lessons(path))


def match_rows(report, rows):
    evidence = defaultdict(list)
    for flag in report["flags"]:
        key = dict(time=flag["time"], cells=flag["cells"])
        if not evidence[flag["code"]] or evidence[flag["code"]][-1] != key:
            evidence[flag["code"]].append(key)
    for code, hit in contexts(report):
        evidence[code].append(hit)
    windows = [report[key] for key in ("window", "second_window") if key in report]
    matches, skipped, missing, outside = [], [], [], []
    for row in rows:
        code = row["trigger"]
        if row["status"] != "retested":
            skipped.append(row["id"])
        elif (code.startswith("path_") and report["geometry"] != "sampled" and not evidence[code] or
              code in {"hand_overlap", "short_transfer", "zero_transfer", "impossible_transfer"} and not report["hands_labelled"]):
            missing.append(row["id"])
        elif evidence[code]:
            hits = [hit for hit in evidence[code] if not windows or
                    any(w["start"] <= hit["time"] < w["end"] for w in windows)]
            if len(hits) < len(evidence[code]):
                outside.append(dict(id=row["id"], count=len(evidence[code])-len(hits)))
            if hits:
                matches.append(dict(**row, occurrences=hits))
    return dict(matches=matches, skipped=skipped, unavailable=missing, outside_window=outside)
