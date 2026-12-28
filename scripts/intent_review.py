"""Check explicit musical intentions in a finished draft. Never infer taste or voice labels."""
import argparse
import json
import math
import re
from pathlib import Path

from chart_review import run, window_summary, blocks_export
from music_review import cue_map, compare_phrases


def arcs(events, a, b, max_gap):
    """Adjacent, single outer TAPs. A sweep needs same-hand evidence to confirm."""
    runs, seq, direction = [], [], 0
    def finish():
        if len(seq)>=4:
            streaks=[]
            for p in seq:
                if not streaks or streaks[-1]["hand"]!=p["hand"]:
                    streaks.append(dict(hand=p["hand"],cells=[]))
                streaks[-1]["cells"].append(p["cell"])
            sweeps=[g for g in streaks if g["hand"] and len(g["cells"])>=4]
            runs.append(dict(sweeps=sweeps,relay=len(sweeps)>=2 and len(sweeps)==len(streaks),start=seq[0]["start"],end=seq[-1]["start"],
                pads=[p["pad"] for p in seq],cells=[p["cell"] for p in seq],
                same_hand=bool(seq[0]["hand"]) and len({p["hand"] for p in seq})==1,
                full_turn=len(seq)>=8))
    groups = {}
    for e in events:
        if a<=e["start"]<b and e["kind"]!="slide":
            groups.setdefault(e["start"],[]).append(e)
    for group in groups.values():
        p = group[0]
        if len(group)!=1 or p["kind"]!="tap" or not p["pad"].isdigit():
            finish()
            seq,direction = [],0
            continue
        if seq:
            step = (int(p["pad"])-int(seq[-1]["pad"]))%8
            if step not in (1,7) or p["start"]-seq[-1]["start"]>max_gap+1e-8:
                finish()
                seq,direction = [],0
            elif direction and step!=direction:
                finish()
                seq,direction = seq[-1:],step
            else:
                direction = step
        seq.append(p)
    finish()
    return runs


def review(report, plan):
    if not isinstance(plan, dict) or not isinstance(plan.get("phrases"), list) or not plan["phrases"]:
        raise ValueError("Provide a nonempty phrases array")
    if set(plan)-{"phrases","slot"} or plan.get("slot",report["chart"]) != report["chart"]:
        raise ValueError("Check plan keys and chart slot")
    result, spans, missing, manual = [], {}, [], []
    events = report["events"]
    for row in plan["phrases"]:
        if not isinstance(row,dict) or set(row)-{"name","start","end","idea","return_of","cues","rest","avoid","gesture","max_gap"}:
            raise ValueError("Unknown phrase fields")
        name = row.get("name")
        a,b = row.get("start"),row.get("end")
        if (not isinstance(name,str) or not name.strip() or name in spans or
                any(type(n) not in (int,float) or not math.isfinite(n) for n in (a,b))
                or not report["first"]<=a<b<=report["terminator"]):
            raise ValueError("Need unique phrase names and valid start/end times")
        info = window_summary(events,a,b)
        risks = [f for f in report["flags"] if a<=f["time"]<b]
        out = dict(name=name,idea=row.get("idea"),window=info,flags=risks,cues=[],missed=[])
        if "idea" in row:
            if not isinstance(row["idea"],str) or not row["idea"].strip():
                raise ValueError("idea must be nonempty text")
            manual.append(dict(name=name,idea=row["idea"],reason="creative intent needs listening or playtest"))
        if "gesture" in row:
            desire = row["gesture"]
            limit = row.get("max_gap",.20)
            if desire not in ("sweep","turn","relay") or type(limit) not in (float,int) or not 0<limit<=1:
                raise ValueError("Check gesture and max_gap seconds")
            out["arcs"] = arcs(events,a,b,limit)
            if not any(x[{"turn":"full_turn","sweep":"sweeps","relay":"relay"}[desire]] for x in out["arcs"]):
                out["missed"].append(desire+" not confirmed")
        if "return_of" in row:
            ref = row["return_of"]
            if not isinstance(ref,str) or ref not in spans:
                raise ValueError("return_of needs an earlier phrase name")
            if a<spans[ref][1]:
                raise ValueError("A return must follow its source")
            out["comparison"] = compare_phrases(events,spans[ref],(a,b))
            if not info["new_inputs"] and not sum(info["sustained_task_seconds"].values()):
                out["missed"].append("empty return")
            if not out["comparison"]["shared_offsets_s"]:
                manual.append(dict(name=name,reason="no common attack offsets, verify the intended variation"))
        if row.get("rest") is True and (info["new_inputs"] or sum(info["sustained_task_seconds"].values())):
            out["missed"].append("rest occupied")
        if "rest" in row and type(row["rest"]) is not bool:
            raise ValueError("rest must be boolean")
        avoid = row.get("avoid",[])
        if not isinstance(avoid,list) or not all(isinstance(v,str) for v in avoid) or not set(avoid)<= {"tap","head","slide","hold","touch","pair"}:
            raise ValueError("unknown avoid value")
        for k in avoid:
            if k=="pair":
                found = info["simultaneous_instants"]>0
            else:
                found = any(e["kind"]==k and e["start"]<b and (e["start"]>=a or e["end"]>a) for e in events)
            if found:
                out["missed"].append("avoid "+k)
        if not isinstance(row.get("cues",[]),list):
            raise ValueError("cues must be an array")
        for cue in row.get("cues",[]):
            if not isinstance(cue,dict) or set(cue)!={"time","action"}:
                raise ValueError("Cue needs time and action")
            t,want = cue["time"],cue["action"]
            if type(t) not in (int,float) or not a<=t<b or want not in (
                    "tap","touch","head","hold","launch","tail","release","pair","break","break_tail","silent"):
                raise ValueError("Check cue action and phrase bounds")
            actual = cue_map(events,[t],report["first"],report["terminator"])[0]
            hits = actual["coincident"]
            actions = [x["action"] for x in hits]
            ok = want in actions
            if want=="pair":
                ok = sum(act in ("head","hold","tap","touch") for act in actions)>=2
            if want=="break":
                ok = any(x["action"] in ("tap","head","hold") and (x["note"][1:2]=="b" or x["note"][1:3]=="xb" or (x["action"]=="hold" and "b" in x["note"])) for x in hits)
            if want=="break_tail":
                ok = any(x["action"]=="tail" and (x["note"].endswith("b") or
                         re.search(r"[1-8]b\[",x["note"])) for x in hits)
            if want=="silent":
                ok = not hits and not actual["continuing"]
            out["cues"].append(dict(expected=want,met=ok,**actual))
            if not ok:
                out["missed"].append(f"{t} {want}")
        # Identify decisions still requiring humans; a changed symbol isn't a musical judgement.
        if out["missed"]:
            missing.append(name)
        spans[name] = (a,b)
        result.append(out)
    return dict(chart=report["chart"],blocked=blocks_export(report),unmet=missing,
                manual_review=manual,phrases=result)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("chart",type=Path)
    ap.add_argument("plan",type=Path)
    ap.add_argument("--difficulty",type=int)
    ap.add_argument("--draft",action="store_true")
    args = ap.parse_args()
    report,_ = run(args.chart.read_text("utf-8-sig"),draft=args.draft,
                   difficulty=args.difficulty,pseudo_each=not args.draft)
    data = review(report,json.loads(args.plan.read_text("utf-8-sig")))
    print(json.dumps(data,ensure_ascii=False,indent=2))
    return 1 if data["blocked"] or data["unmet"] else 2 if data["manual_review"] else 0


if __name__=="__main__":
    raise SystemExit(main())
