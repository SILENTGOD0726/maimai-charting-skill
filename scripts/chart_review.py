#!/usr/bin/env python3
"""Compile hand-labelled simai and review nominal timing. See references/review-cli.md."""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import defaultdict
from fractions import Fraction as F
from pathlib import Path

from quick_lint import FIELD, lint, sections
from phrase_review import experience, rehearsal_points
from music_review import add_window_details, compare_phrases, cue_map

TOUCH = r"(?:[ABDE][1-8]|C[12]?)"
SEGMENT = re.compile(r"(V[1-8]{2}|(?:pp|qq|[-<>^vpqszw])[1-8])(?:\[([^\[\]]+)\])?")
CONTROL = re.compile(r"\(([^()]+)\)|\{([^{}]+)\}")
LABEL = re.compile(r"([LR])(?:>([LR]))?:")
EPS = 1e-8
BLOCKING = frozenset({"hand_overlap", "cut_by_E", "no_tail_margin", "impossible_transfer", "duplicate_tap"})


def blocks_export(report):
    return any(flag["code"] in BLOCKING for flag in report["flags"])


def number(text, *, zero=False):
    if not re.fullmatch(r"\d{1,9}(?:\.\d{1,12})?|\.\d{1,12}", text):
        raise ValueError(f"unsupported number {text!r}")
    value = F(text)
    if not value and not zero:
        raise ValueError("positive value required")
    return value


def timing(spec, bpm, slide):
    """Resolve a wait once per track. A local BPM overrides the global BPM."""
    wait = None
    if "##" in spec:
        if not slide:
            raise ValueError("explicit wait on HOLD")
        raw, spec = spec.split("##", 1)
        wait = number(raw, zero=True)
    if "#" in spec:
        tempo, spec = spec.split("#", 1)
        if not tempo:
            if slide or ":" in spec:
                raise ValueError("ambiguous # duration")
            return F(0), number(spec)
        bpm = number(tempo)
    elif ":" not in spec and wait is None:
        raise ValueError("duration needs a divider or explicit seconds")
    if ":" in spec:
        divisor, count = spec.split(":", 1)
        if bpm is None or not (divisor.isdigit() and count.isdigit()):
            raise ValueError("relative duration needs BPM and integer grid/count")
        duration = 240 * number(count) / (bpm * number(divisor))
    elif slide:
        duration = number(spec)
    else:
        raise ValueError("unsupported HOLD duration")
    if slide and wait is None:
        if bpm is None:
            raise ValueError("missing BPM for slide wait")
        wait = 60 / bpm
    return wait or F(0), duration


def parse_track(start, text, bpm):
    parts, specs = [], []
    i = 0
    while i < len(text):
        m = SEGMENT.match(text, i)
        if not m:
            raise ValueError(f"unsupported slide segment {text[i:]!r}")
        part, spec = m.groups()
        delta = (int(part[-1]) - int(start)) % 8
        shape = part[0]
        if shape == "V":
            turn = (int(part[1]) - int(start)) % 8
            valid = (turn == 6 and 1 <= delta <= 4) or (turn == 2 and 4 <= delta <= 7)
        elif shape == "-":
            valid = 2 <= delta <= 6
        elif shape in "^v":
            valid = delta not in (0, 4)
        elif shape in "szw":
            valid = delta == 4
        else:
            valid = True
        if not valid:
            raise ValueError(f"unsupported endpoints {start + part}")
        parts.append(start + part)
        start, i = part[-1], m.end()
        if spec:
            if specs and "##" in spec:
                raise ValueError("explicit wait after first chain segment")
            specs.append(timing(spec, bpm, True))
        elif specs:
            raise ValueError("incomplete chain timing")
    if not parts or len(specs) not in (1, len(parts)) or not text.endswith("]"):
        raise ValueError("missing or mixed chain timing")
    if any("w" in p for p in parts) and len(parts) > 1:
        raise ValueError("unsupported chained fan")
    return parts, specs[0][0], [d for _, d in specs]


def parse_chart(body, first, draft, positions=None, line=1, column=1, pseudo_each=False):
    events, clean = [], []
    bpm = grid = None
    absolute = False
    now = first
    end = None
    cells = body.split(",")
    for cell, raw in enumerate(cells, 1):
        if positions is not None:
            leading = raw[:len(raw)-len(raw.lstrip())]
            positions[cell] = dict(cell=cell, line=line + leading.count("\n"),
                column=(1 if "\n" in leading else column) + len(leading.rsplit("\n", 1)[-1]),
                cell_s=float(now))
            line += raw.count("\n")
            column = (1 if "\n" in raw else column) + len(raw.rsplit("\n", 1)[-1]) + 1
        token = "".join(raw.split())
        if not token and cell == len(cells):
            # The last comma may own the newline separating E from &des.
            # Losing it would join two metadata fields in the exported file.
            clean.append(raw)
            break
        if end is not None:
            raise ValueError(f"cell {cell}: content after E")
        try:
            while True:
                m = CONTROL.match(token)
                if not m:
                    break
                if m[1]:
                    bpm = number(m[1])
                else:
                    absolute = m[2].startswith("#")
                    grid = number(m[2][1:] if absolute else m[2])
                token = token[m.end():]
            if token == "E":
                end = now
                clean.append(raw)
                continue
            if grid is None or (not absolute and bpm is None):
                raise ValueError("explicit grid and applicable BPM required")
            groups = token.split(chr(96)) if pseudo_each else [token]
            if len(groups) > 1 and not all(groups):
                raise ValueError("empty pseudo EACH group")
            for group_index, item in ((i, note) for i, g in enumerate(groups)
                                      for note in (g.split("/") if token else [])):
                delay = F(group_index, 1000)
                hand = slide_hand = None
                if draft:
                    label = LABEL.match(item)
                    if not label:
                        raise ValueError("each draft note needs L: or R:")
                    hand, slide_hand, item = label[1], label[2], item[label.end():]
                if re.fullmatch("[1-8]{2}", item) and not draft:
                    notes = list(item)
                else:
                    notes = [item]
                for note in notes:
                    def add(kind, pad, start, finish, **kwargs):
                        if pad in ("C1", "C2"):
                            pad = "C"
                        actor = slide_hand if kind == "slide" and slide_hand else hand
                        events.append(dict(cell=cell, note=note, hand=actor, kind=kind,
                                           pad=pad, start=float(start + delay), end=float(finish + delay), **kwargs))

                    tap = re.fullmatch(r"([1-8])(?:bx|xb|b|x|\${1,2})?|(" + TOUCH + r")f?", note)
                    hold = re.fullmatch(r"([1-8]|" + TOUCH + r")([bxhf]+)\[([^\[\]]+)\]", note)
                    if not draft and not hold:
                        # Plain files may use an instantaneous HOLD or a trailing BREAK.
                        if re.fullmatch(r"([1-8]|" + TOUCH + r")[bxhf]*h[bxhf]*", note):
                            hold = re.fullmatch(r"([1-8]|" + TOUCH + r")([bxhf]+)\[([^\[\]]+)\]", note+"[1280:1]")
                        elif re.fullmatch(r"[1-8][xh]+\[[^\[\]]+\]b", note):
                            hold = re.fullmatch(r"([1-8])([xh]+)\[([^\[\]]+)\]b", note)
                    slide = re.fullmatch(r"([1-8])(?:bx|xb|b|x|@)?([-<>^vpqsVzw].*)", note)
                    if slide_hand and not slide:
                        raise ValueError("a second hand label requires a slide")
                    if tap:
                        add("tap" if tap[1] else "touch", tap[1] or tap[2], now, now)
                    elif hold:
                        mods = hold[2]
                        allowed = "hf" if not hold[1].isdigit() else "bxh"
                        if "h" not in mods or len(set(mods)) != len(mods) or set(mods) - set(allowed):
                            raise ValueError(f"unsupported HOLD modifiers {mods!r}")
                        _, duration = timing(hold[3], bpm, False)
                        add("hold", hold[1], now, now + duration)
                    elif slide:
                        tracks = slide[2].split("*")
                        if draft and (len(tracks) > 1 or "w" in note):
                            raise ValueError("hand labels cannot express branches/fan; use plain review")
                        add("head", slide[1], now, now)
                        first_wait = None
                        for track in tracks:
                            # Some community transcriptions place the break flag before
                            # the final duration. Accept this spelling only for read-only study.
                            if not draft:
                                track = re.sub(r"(?<=[1-8])b(?=\[[^\[\]]+\]$)", "", track)
                            parts, wait, lengths = parse_track(slide[1], track.removesuffix("b"), bpm)
                            if first_wait is not None and wait != first_wait:
                                raise ValueError("different branch waits require engine-specific review")
                            first_wait = wait
                            add("slide", slide[1], now + wait, now + wait + sum(lengths),
                                parts=parts, lengths=list(map(float, lengths)), target=parts[-1][-1])
                    else:
                        raise ValueError(f"unsupported note {note!r}")
            clean.append(LABEL.sub("", raw) if draft else raw)
            now += grid if absolute else 240 / (bpm * grid)
        except ValueError as exc:
            raise ValueError(f"cell {cell}: {exc}") from exc
    if end is None:
        raise ValueError("missing standalone E at chart end; check tail duration before adding it")
    if not events:
        raise ValueError("no notes in selected chart")
    return sorted(events, key=lambda p: p["start"]), float(end), ",".join(clean)


def transfers(events):
    """Return each outer-key transfer, using the *exit* of the previous task."""
    previous = {}
    result = []
    for p in events:
        hand = p["hand"]
        prior = previous.get(hand)
        if not hand:
            continue
        if prior and prior["start"] == p["start"] and prior["pad"] == p["pad"]:
            if prior["kind"] == "slide" and p["kind"] in ("tap", "head"):
                continue
            if p["kind"] == "slide" and prior["kind"] in ("tap", "head"):
                previous[hand] = p
                continue
        if prior:
            a, b = prior.get("target", prior["pad"]), p["pad"]
            gap = p["start"] - prior["end"]
            distance = None
            if (a == "C" and b.isdigit()) or (b == "C" and a.isdigit()):
                distance = 1.0
            elif a.isdigit() and b.isdigit():
                distance = 2 * math.sin(abs(int(a) - int(b)) * math.pi / 8)
            result.append(dict(hand=hand, cells=[prior["cell"], p["cell"]], pads=[a, b],
                               time=p["start"], gap_s=gap, chord_R=distance))
        previous[hand] = p
    return result


def review(events, end, repeat_ms):
    flags = []
    def flag(code, t, tasks):
        flags.append(dict(code=code, time=t, cells=[p["cell"] for p in tasks],
                          notes=[p["note"] for p in tasks]))

    by_time = defaultdict(list)
    for p in events:
        by_time[p["start"]].append(p)
        if p["end"] > end + EPS:
            flag("cut_by_E", end, [p])
        elif abs(p["end"] - end) < EPS:
            flag("no_tail_margin", end, [p])
    active, previous, tails, gaps = [], {}, {}, []
    free = None
    for t, group in sorted(by_time.items()):
        if free is not None and t > free + EPS:
            gaps.append([free, t])
        free = max([t, free if free is not None else t] + [p["end"] for p in group])
        finishing = [p for p in active if abs(p["end"] - t) <= EPS]
        active = [p for p in active if p["end"] > t + EPS]
        moving = [p for p in group if p["kind"] == "slide"]
        hits = [p for p in group if p["kind"] != "slide"]
        tasks = active + moving[:]
        for p in moving:
            if any("w" in part for part in p["parts"]):
                flag("fan_manual", t, [p])
        for p in finishing:
            for q in group:
                if p["hand"] and p["hand"] == q["hand"]:
                    flag("zero_transfer", t, [p, q])
                elif p["kind"] == "hold" and p["pad"] == q["pad"]:
                    flag("hold_tail_contact", t, [p, q])
        available = moving[:]
        for p in hits:
            pad = p["pad"]
            prior = previous.get(pad)
            if (prior and prior["kind"] == p["kind"] == "tap"
                    and prior["start"] == t):
                flag("duplicate_tap", t, [prior, p])
            elif prior and t - prior["end"] <= repeat_ms / 1000 + EPS:
                flag("repeat_or_overlap", t, [prior, p])
                flags[-1]["gap_s"] = t - prior["end"]
            previous[pad] = p
            for slide in available:
                if pad == slide["pad"] and p["kind"] in ("tap", "head"):
                    flag("launch_contact", t, [slide, p])
                    if p["hand"] == slide["hand"]:
                        available.remove(slide)
                        break
            else:
                tasks.append(p)
        if len(tasks) > 2:
            flag("task_pressure", t, tasks)
        for hand in ("L", "R"):
            assigned = [p for p in tasks if p["hand"] == hand]
            if len(assigned) > 1:
                flag("hand_overlap", t, assigned)
        for p in group:
            if p["end"] > t:
                active.append(p)
            if p["kind"] == "slide":
                tails.setdefault(p["target"], []).append(p)
    for p in events:
        if p["kind"] != "slide":
            for slide in tails.get(p["pad"], ()):
                if abs(p["start"] - slide["end"]) <= repeat_ms / 1000 + EPS:
                    flag("near_tail", p["start"], [slide, p])
    return flags, gaps


def window_summary(events, start, end, *, by_hand=True):
    """Clip active intervals, including tasks that begin before the selected phrase."""
    if not (math.isfinite(start) and math.isfinite(end) and start < end):
        raise ValueError("window needs two finite ascending times")
    tasks = [p for p in events if p["start"] < end and p["end"] >= start]
    attacks = [p for p in tasks if p["start"] >= start and p["kind"] != "slide"]
    occupied = defaultdict(float)
    free, gaps = start, []
    for p in tasks:
        a, b = max(start, p["start"]), min(end, p["end"])
        if a > free + EPS:
            gaps.append([free, a])
        free = max(free, b)
        if b > a:
            occupied[p["hand"] or "unlabelled"] += b - a
    if end > free + EPS:
        gaps.append([free, end])
    summary = dict(
        start=start, end=end, new_inputs=len(attacks),
        attack_times=sorted({p["start"] for p in attacks}),
        carry_in_cells=[p["cell"] for p in tasks if p["start"] < start < p["end"]],
        sustained_task_seconds=dict(occupied), task_free_intervals=gaps,
    )
    if by_hand and events and all(p["hand"] in ("L", "R") for p in events):
        # Keep the whole lead-in: a HOLD or a moving star may cross the left boundary.
        summary["hands"] = {}
        for hand in ("L", "R"):
            side = [p for p in events if p["hand"] == hand]
            detail = window_summary(side, start, end, by_hand=False)
            summary["hands"][hand] = {
                key: detail[key] for key in ("new_inputs", "longest_free_s", "task_free_intervals",
                                             "carry_in_cells", "carry_out_cells")
            }
    return add_window_details(summary, events, start, end)


def run(text, draft=False, repeat_ms=200, geometry=None, difficulty=None, window=None,
        compare=None, cues=None, pseudo_each=False):
    if pseudo_each and draft:
        raise ValueError("pseudo EACH is read-only")
    text = text.lstrip("\ufeff")
    charts, issues = sections(text)
    if issues:
        raise ValueError(str(issues))
    if difficulty is not None:
        charts = [(name, body) for name, body in charts if name == f"inote_{difficulty}"]
    if len(charts) != 1 or (draft and len(sections(text)[0]) > 1):
        raise ValueError("select one existing chart with --difficulty N; drafts must contain one chart")
    name, body = charts[0]
    fields = dict(FIELD.findall(text))
    if fields and text[:next(FIELD.finditer(text)).start()].strip():
        raise ValueError("unparsed content before first metadata field")
    raw_first = fields.get("first", "0").strip()
    first = number(raw_first.removeprefix("-"), zero=True) * (-1 if raw_first.startswith("-") else 1)
    if draft and re.search(r"[LR]\s*[>:]\s+|[LR]\s+[>:]", body):
        raise ValueError("write hand labels next to notes, e.g. L:8")
    base = 0 if name == "chart" else next(m.start(2) for m in FIELD.finditer(text) if m[1] == name)
    positions = {}
    comment_lines = []
    if not draft:
        def mask_comment(m):
            comment_lines.append(text.count("\n", 0, base + m.start()) + 1)
            return " " * len(m[0])
        body = re.sub(r"(?m)^[ \t]*\|\|[^\r\n]*", mask_comment, body)
    events, end, plain = parse_chart(body, first, draft, positions,
        text.count("\n", 0, base) + 1, base - text.rfind("\n", 0, base), pseudo_each=pseudo_each)
    if draft:
        replay, replay_end, _ = parse_chart(plain, first, False)
        if replay_end != end or [dict(p, hand=None) for p in events] != replay:
            raise ValueError("export changed event timing or content")
    flags, gaps = review(events, end, repeat_ms)
    if geometry:
        from path_review import inspect_paths
        flags.extend(inspect_paths(events, geometry))
    output = plain if draft and name == "chart" else text
    if name != "chart" and draft:
        start = next(m.start(2) for m in FIELD.finditer(text) if m[1] == name)
        output = text[:start] + plain + text[start + len(body):]
        if sections(output) != ([(name, plain)], []):
            raise ValueError("export changed chart boundaries or metadata")
    errors = lint(plain)
    if errors:
        raise ValueError(str(errors))
    moves = transfers(events)
    blocked_moves = set()
    for move in moves:
        if move["gap_s"] == 0 and move["chord_R"] is not None and (
                move["chord_R"] >= 1.4 or "C" in move["pads"]):
            blocked_moves.add((move["time"], tuple(move["cells"])))
            flags.append(dict(code="impossible_transfer", **move))
        if move["gap_s"] <= 0 or move["chord_R"] is None:
            continue
        if move["chord_R"] >= 1.4 and move["gap_s"] <= repeat_ms / 1000 + EPS:
            flags.append(dict(code="short_transfer", **move))
    flags = [f for f in flags if f["code"] != "zero_transfer" or
             (f["time"], tuple(f["cells"])) not in blocked_moves]
    for issue in flags:
        issue["source"] = [positions[cell] for cell in dict.fromkeys(issue["cells"])]
    report = dict(chart=name, source_cells={p["cell"]: positions[p["cell"]] for p in events},
                  first=float(first), first_assumed="first" not in fields,
                  terminator=end, last_action=max(p["end"] for p in events),
                  hands_labelled=draft, geometry="sampled" if geometry else "not_checked",
                  repeat_ms=repeat_ms, flags=flags, task_free_intervals=gaps, events=events,
                  transfers=moves)
    if not draft:
        report["comment_lines"] = comment_lines
        report["pseudo_each_cells"] = [i for i,c in enumerate(body.split(","), 1) if chr(96) in c]
        report["instant_hold_cells"] = sorted({p["cell"] for p in events
            if p["kind"] == "hold" and "[" not in p["note"]})
        report["alternate_break_cells"] = sorted({p["cell"] for p in events
            if (p["kind"] == "hold" and p["note"].endswith("]b")) or
            p["kind"] == "slide" and re.search(r"[1-8]b\[", p["note"])})
    for name, bounds in (("window", window), ("second_window", compare)):
        if bounds is None:
            continue
        if bounds[0] < float(first) or bounds[1] > end:
            raise ValueError("window outside chart timeline")
        report[name] = window_summary(events, *bounds)
    if compare is not None:
        if window is None:
            raise ValueError("--compare requires --window")
        report["comparison"] = compare_phrases(events, window, compare)
    if cues is not None:
        report["cues"] = cue_map(events, cues, float(first), end)
    report["experience"] = experience(events,float(first),end)
    if draft:
        report["experience"]["rehearsal"]=rehearsal_points(events,moves)
    return report, output


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("file", type=Path)
    ap.add_argument("--draft", action="store_true")
    ap.add_argument("--pseudo-each", action="store_true", help="read-only 1 ms simai pseudo EACH")
    ap.add_argument("--export", type=Path, help="new simai file; requires --draft")
    ap.add_argument("--difficulty", type=int)
    ap.add_argument("--repeat-ms", type=int, default=200)
    ap.add_argument("--window", nargs=2, type=float, metavar=("START", "END"), help="phrase in seconds")
    ap.add_argument("--compare", nargs=2, type=float, metavar=("START", "END"),
                    help="second aligned phrase with the same duration as --window")
    ap.add_argument("--cue", type=float, nargs="+", help="selected musical landmarks in seconds")
    ap.add_argument("--audio", type=Path, help="local music for --window; needs FFmpeg, NumPy and SciPy")
    ap.add_argument("--lessons", type=Path, help="match local, reviewed project lessons to this chart")
    ap.add_argument("--geometry", type=Path, help="trusted local MaiMuriDX source directory")
    args = ap.parse_args()
    if args.repeat_ms < 0 or (args.export and not args.draft):
        ap.error("nonnegative --repeat-ms and --draft for --export required")
    try:
        report, output = run(args.file.read_text(encoding="utf-8-sig"), args.draft,
                             args.repeat_ms, args.geometry, args.difficulty, args.window,
                             args.compare, args.cue, pseudo_each=args.pseudo_each)
        if args.lessons:
            from project_lessons import match_lessons
            report["lessons"] = match_lessons(report, args.lessons)
        if args.audio:
            from audio_review import inspect_audio
            report["audio"] = inspect_audio(args.audio, report, args.cue)
        blocked = blocks_export(report)
        if args.export and not blocked:
            with args.export.open("x", encoding="utf-8", newline="\n") as fp:
                fp.write(output)
        report["exported"] = bool(args.export and not blocked)
        print(json.dumps(report, ensure_ascii=True, indent=2))
        return int(blocked)
    except (ValueError, OSError, ImportError, KeyError, AttributeError, TypeError, SyntaxError, ArithmeticError) as exc:
        print(f"Review incomplete: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
