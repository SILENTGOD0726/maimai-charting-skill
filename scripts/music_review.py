"""Describe how a score places attacks, movement and releases on supplied musical cues."""
from collections import Counter, defaultdict
import math

# Allows timings copied to three decimal places. This is not a judgement window.
ROUNDING = 0.001


def group_attacks(events, start, end):
    groups = defaultdict(list)
    for event in events:
        if start <= event["start"] < end and event["kind"] != "slide":
            groups[event["start"] - start].append(event)
    return groups


def fingerprint(group):
    return sorted((e["kind"], e["pad"], e["note"]) for e in group)


def motion_fingerprint(group, routes):
    """Ignore absolute pad numbers. Keep duration, gesture and relative path. Hand labels are optional."""
    def motion(e):
        note = e["note"]
        zone = "" if e["pad"].isdigit() else e["pad"][0]
        tracks = []
        if e["kind"] == "head":
            for s in routes[(e["cell"], note)]:
                # Simai angle brackets depend on the start side. Preserve their
                # notation here, without claiming equivalence of actual geometry.
                path = tuple("".join(str((int(c)-int(part[0]))%8) if c.isdigit() else c
                                     for c in part[1:]) for part in s["parts"])
                tracks.append((round(s["start"]-e["start"], 5), path,
                               tuple(round(x, 5) for x in s["lengths"])))
        marks = "".join(c for c in note if c in "bx$f@")
        return (e["kind"], zone, marks, e["kind"]=="head" and note.endswith("b"),
                round(e["end"]-e["start"], 5), tuple(sorted(tracks)))
    return sorted(map(motion, group))


def compare_phrases(events, first, second):
    """Compare the same span in seconds. Report transcribed changes without scoring them."""
    if abs((first[1] - first[0]) - (second[1] - second[0])) > ROUNDING + 1e-9:
        raise ValueError("compare equal durations only; align tempo changes separately")
    a, b = (group_attacks(events, *window) for window in (first, second))
    shared, altered, only_a, only_b = [], [], [], []
    changed, moved = [], []
    routes = defaultdict(list)
    for e in events:
        if e["kind"] == "slide":
            routes[(e["cell"], e["note"])].append(e)
    left, right = sorted(a), sorted(b)
    i = j = 0
    while i < len(left) and j < len(right):
        x, y = left[i], right[j]
        if abs(x-y) <= ROUNDING + 1e-9:
            shared.append(x)
            if fingerprint(a[x]) != fingerprint(b[y]):
                altered.append(x)
            if motion_fingerprint(a[x], routes) != motion_fingerprint(b[y], routes):
                changed.append(x)
            elif sorted(e["pad"] for e in a[x]) != sorted(e["pad"] for e in b[y]):
                moved.append(x)
            i += 1
            j += 1
        elif x < y:
            only_a.append(x)
            i += 1
        else:
            only_b.append(y)
            j += 1
    only_a.extend(left[i:])
    only_b.extend(right[j:])
    return dict(shared_offsets_s=shared, changed_notation_offsets_s=altered,
                changed_action_offsets_s=changed, position_only_offsets_s=moved,
                first_only_offsets_s=only_a, second_only_offsets_s=only_b)


def add_window_details(summary, events, start, end):
    groups = group_attacks(events, start, end)
    counts = Counter(p["kind"] for p in events if start <= p["start"] < end)
    summary.update(attack_instants=len(groups),
                   simultaneous_instants=sum(len(g) > 1 for g in groups.values()),
                   starts_by_kind=dict(counts),
                   carry_out_cells=[p["cell"] for p in events if p["start"] < end < p["end"]],
                   longest_free_s=max((b-a for a,b in summary["task_free_intervals"]), default=0))
    return summary


def cue_map(events, cues, first, end):
    """Show the chart action at each supplied cue, without inferring a musical voice."""
    actions = []
    for event in events:
        kind = event["kind"]
        actions.append((event["start"], "launch" if kind == "slide" else kind, event))
        if kind in ("slide", "hold"):
            actions.append((event["end"], "tail" if kind == "slide" else "release", event))
    result = []
    for cue in cues:
        if not math.isfinite(cue) or not first <= cue <= end:
            raise ValueError("cue outside chart timeline")
        aligned = [dict(action=k, cell=p["cell"], note=p["note"], hand=p["hand"], delta_s=t-cue)
                   for t,k,p in actions if abs(t-cue) <= ROUNDING + 1e-9]
        holding = [dict(kind=p["kind"], cell=p["cell"], note=p["note"], hand=p["hand"])
                   for p in events if p["start"] + ROUNDING < cue < p["end"] - ROUNDING]
        result.append(dict(time=cue, coincident=aligned, continuing=holding))
    return result
