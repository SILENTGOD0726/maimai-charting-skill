"""Observable play patterns, never a grade or a verdict on the music."""
from collections import Counter, defaultdict
from itertools import groupby


def hand_cycles(events):
    """Repeated TAP routes are listening cues, including intentional ostinatos."""
    found=[]
    for hand in ("L","R"):
        chain=[]
        def scan():
            i=0
            pads=[e["pad"] for e in chain]
            while i+11<len(pads):
                previous=i
                for period in range(2,9):
                    size=max(12,3*period)
                    if i+size>len(pads):
                        break
                    if pads[i:i+size-period]!=pads[i+period:i+size]:
                        continue
                    if len(set(pads[i:i+period]))<2:
                        continue
                    j=i+size
                    while j<len(pads) and pads[j]==pads[j-period]:
                        j+=1
                    found.append(dict(hand=hand,time=round(chain[i]["start"],4),
                                      end=round(chain[j-1]["start"],4),hits=j-i,
                                      pattern=pads[i:i+period]))
                    i=j
                    break
                if i==previous:
                    i+=1
        for e in events:
            if e.get("hand")!=hand:
                continue
            if e["kind"]!="tap" or (chain and e["start"]-chain[-1]["start"]>.65+1e-8):
                scan()
                chain=[]
            if e["kind"]=="tap":
                chain.append(e)
        scan()
    return sorted(found,key=lambda row:row["time"])


def rehearsal_points(events, moves):
    """Pick short same-hand sequences whose exits deserve an original-speed test."""
    last = {}
    sustained = {(e["hand"], e["cell"]) for e in events
                 if e.get("hand") and e["kind"] in ("slide", "hold")}
    ranked = []
    for move in moves:
        hand = move["hand"]
        prev = last.get(hand)
        last[hand] = move
        gap, distance = move["gap_s"], move["chord_R"]
        if distance is None or gap <= 0:
            continue
        if distance >= 1.4 and gap <= .32 and (hand, move["cells"][0]) in sustained:
            ranked.append((distance/gap, "release_reach", move, None))
        if (prev and prev["chord_R"] is not None and min(distance,prev["chord_R"]) >= 1.4
                and move["time"]-prev["time"] <= .32 and 0 < prev["gap_s"] <= .32
                and prev["pads"] == move["pads"][::-1]):
            ranked.append(((distance+prev["chord_R"])/(gap+prev["gap_s"]), "wide_return", move, prev))

    found = []
    for _, kind, move, prev in sorted(ranked, key=lambda row: -row[0]):
        at = move["time"]
        if any(r["code"] == kind or abs(r["time"]-at) < 1 for r in found):
            continue
        first = prev or move
        start = first["time"]-first["gap_s"]
        found.append(dict(code=kind, hand=move["hand"], time=round(at,5),
                          start=round(start,5), gap_ms=round(move["gap_s"]*1000),
                          pads=(prev["pads"][:-1] if prev else [])+move["pads"]))
    return found


def experience(events, first, end):
    hits = [p for p in events if p["kind"]!="slide"]
    groups = [list(g) for _,g in groupby(hits,key=lambda e:e["start"])]
    slides = [p for p in events if p["kind"]=="slide"]
    shapes = Counter(part[1:3] if part[1:3] in ("pp","qq") else part[1] for s in slides for part in s["parts"])
    sides, same, longest, streak = 0,0,0,0
    start = longest_at = None
    turns, arcs, short_arcs, turn_runs = [],[],[],[]
    seq = []
    direction = 0

    def finish():
        if len(seq)>=4:
            arcs.append(seq[0]["start"])
        if len(seq)>=8:
            turns.append(seq[0]["start"])
            turn_runs.append(dict(time=round(seq[0]["start"],4),keys=len(seq),
                                  groups_of_eight=len(seq)//8))
        elif len(seq)>=4:
            short_arcs.append(seq[0]["start"])
    prior=None
    for g in groups:
        e=g[0]
        if len(g)>1 or e["kind"]!="tap" or not e["pad"].isdigit():
            prior=None
            finish()
            seq,streak,direction=[],0,0
            continue
        if prior:
            dt=e["start"]-prior["start"]
            if dt<=.35:
                sides+=1
                if (int(prior["pad"])<=4)==(int(e["pad"])<=4):
                    same+=1
                    streak=0
                else:
                    if not streak:
                        start=prior["start"]
                    streak+=1
                    if streak>longest:
                        longest,longest_at=streak,start
            else:
                streak=0
            delta=(int(e["pad"])-int(prior["pad"]))%8
            if dt>.20000001 or delta not in (1,7):
                finish()
                seq,direction=[],0
            elif direction and direction!=delta:
                finish()
                seq,direction=[prior],delta
            else:
                direction=delta
        prior=e
        seq.append(e)
    finish()

    # Mark the first TAP strictly inside a slide, separately from a launch
    # or a tail. Count simultaneous TOUCH pads as one reading checkpoint.
    taps_in_motion, clusters = [], []
    pending, moving = iter(slides), []
    route=next(pending,None)
    for g in groups:
        t=g[0]["start"]
        while route and route["start"]<t-1e-8:
            moving.append(route["end"])
            route=next(pending,None)
        moving=[u for u in moving if u>t+1e-8]
        if moving and any(e["kind"]=="tap" for e in g):
            taps_in_motion.append(t)
        if sum(e["kind"]=="touch" for e in g)>=2:
            clusters.append(t)

    # A pending slide leaves preparation time, not an unconditional rest.
    launches = {}
    for s in slides:
        launches[s["cell"]]=max(launches.get(s["cell"],s["start"]),s["start"])
    cursor=first
    gaps=[]
    for e in events:
        if e["start"]>cursor:
            gaps.append((cursor,e["start"]))
        cursor=max(cursor,e["end"],launches.get(e["cell"],e["end"]) if e["kind"]=="head" else e["end"])
    active_start=groups[0][0]["start"] if groups else first
    complete=defaultdict(int)
    for g in groups:
        complete[int((g[0]["start"]-active_start)//8)]+=1
    counts=[complete[i] for i in range(int((cursor-active_start)//8))]
    warnings=[]
    def warn(code,t):
        warnings.append(dict(code=code,time=round(t,4)))
    cycles=hand_cycles(events)
    if cycles:
        warn("hand_cycle",max(cycles,key=lambda row:row["hits"])["time"])
    if sides>=48 and sides-same>=.9*sides:
        warn("alternation",longest_at)
    elif longest>=22:
        warn("long_alternation",longest_at)
    if len(slides)>=12 and len(shapes)==1:
        warn("one_shape",slides[0]["start"])
    if len(counts)>=5 and min(counts)>=24 and max(counts)<1.35*min(counts):
        warn("flat_density",active_start+8*counts.index(min(counts)))
    if len(turns)>max(3,(cursor-active_start)/24):
        warn("turn_repeat",turns[2])
    selected=[]
    if counts:
        for code,index in (("lighter",counts.index(min(counts))),("busier",counts.index(max(counts)))):
            if selected and selected[0]["time"]==round(active_start+8*index,4):
                continue
            selected.append(dict(code=code,time=round(active_start+8*index,4),count=counts[index]))
    for code,points in (("turn",turns),("arc",short_arcs),
                        ("slide",[p["start"] for p in slides]),
                        ("moving_tap",taps_in_motion),("touch_cluster",clusters)):
        if points:
            selected.append(dict(code=code,time=round(points[0],4)))
    if gaps:
        a,b=max(gaps,key=lambda pair:pair[1]-pair[0] if pair[0]>=active_start else 0)
        if a>=active_start and b-a>=.4:
            selected.append(dict(code="gap",time=round(a,4),duration=round(b-a,3)))
    return dict(hand_cycles=cycles,adjacent_pairs=sides,opposite_pct=round(100*(sides-same)/sides,1) if sides else None,
                longest_cross_chain=longest+1 if longest else 0,shapes=dict(shapes),
                turn_runs=turn_runs,turns=len(turns),runs=len(arcs),pairs=sum(len(g)>1 for g in groups),
                moving_taps=len(taps_in_motion),touch_clusters=len(clusters),
                checkpoints=selected,warnings=warnings)
