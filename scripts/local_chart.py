"""Offline first pass. Inputs are attack measurements, not executable instructions."""
import math
import re
from collections import Counter
from itertools import zip_longest

from chart_review import blocks_export, run
from music_review import compare_phrases
from phrasing import (listen, select_hits, supported_runs, arrivals, dynamics,
                      preview_origin, answers, melodic_changes, phrase_breaths)

NAMES = {1: "EASY", 2: "BASIC", 3: "ADVANCED", 4: "EXPERT",
         5: "MASTER", 6: "Re:MASTER", 7: "宴"}
# Candidate spacing and recovery between independent strikes in seconds.
PROFILES = {1:(8,.48), 2:(4,.38), 3:(2,.29), 4:(2,.20),
            5:(1,.153), 6:(1,.14), 7:(2,.215)}


def scalar(v, low, high):
    if type(v) not in (int, float) or not low <= v <= high:
        raise ValueError("请检查时长、拍点和起音数据。")
    return v


def contour(cells, candidates, strength, colour, step):
    """Change a single star's route only after the other hand is scheduled."""
    last = -100.
    for k, pad, target, travel, echo in candidates:
        start, end = k+4, k+4+travel
        if start*step-last < 1.2:
            continue
        # The other hand can only be tapping on the opposite rim. Keep
        # extra space at the two seams for the wider inward loop.
        around = cells[max(k+1,start-math.ceil(.25/step)):end+1+math.ceil(.06/step)]
        if any(c and (len(c)!=3 or not c[-1].isdigit()) for c in around):
            continue
        mid = start+travel//2
        seconds = travel*step
        accent = strength[mid]>=.52 and strength[mid]>1.18*max(strength[mid-1],strength[mid+1])
        change = abs(colour[start]-colour[end-1])>=4
        if seconds>=.39 and accent:
            shape = "v"
        elif (seconds>=.54 and (change or echo) and
              not any(c and c[-1] in "1458" for c in around)):
            shape = "p" if pad<target else "q"
        else:
            continue
        cells[k] = cells[k][:3]+shape+cells[k][4:]
        last = end*step


def arrange(slot, bpm, first, duration, attacks, energy_db, level, no_slides, rest,
            brightness=(), style="balanced", breaks=(), bands=(), changes=(), easy_reach=False):
    step = 15 / bpm
    count = math.ceil((duration-first)/step-1e-9)
    grade = float(level.rstrip("+"))+.5*level.endswith("+") if level else None
    spacing, recovery = PROFILES[slot]
    if grade is not None:
        recovery = max(recovery,.30-.011*grade)
        if grade<12:
            spacing = max(spacing,2 if grade>=6 else 4)
    strength, volume, colour, section, phrases = listen(
        attacks,energy_db,brightness,first,step,count,bands,changes)
    def time(k):
        return first+step*k
    for k in range(count):
        if any(a<=time(k)<b for a,b in breaks):
            strength[k]=0.
    breaths=phrase_breaths(energy_db,strength,first,step,duration)
    dynamics(phrases,strength)
    melody={}
    original_power=strength.copy()
    if style!="rhythm":
        for frame,direction in changes:
            t=frame/100
            k=round((t-first)/step)
            if (k<0 or k>=count or abs(time(k)-t)>min(step*.34,.036) or k%spacing
                    or any(a<=time(k)<b for a,b in (*breaks,*breaths))):
                continue
            # A measured pitch change can promote existing evidence or add
            # one quiet strike. Don't duplicate a nearby ordinary attack.
            radius=max(1,math.ceil(.050/step))
            if max(original_power[max(0,k-radius):k]+original_power[k+1:k+radius+1],
                   default=0) > max(.32,original_power[k]+.1):
                continue
            melody[k]=direction
            strength[k]=max(strength[k],.48)
    picked=select_hits(original_power,section,phrases,step,slot,grade,spacing)
    # A newly heard note may replace a weak fill, never an already selected
    # accent. Allow two independent pitches per four beats if there is room.
    for phrase in phrases:
        a,b=phrase["a"],phrase["b"]
        for start in range(a,b,16):
            stop=min(b,start+16)
            added=0
            for k in range(start,stop):
                if k not in melody or k in picked:
                    continue
                if added==2 or any(q in picked and original_power[q]>=.50
                                  for q in range(max(a,k-1),min(b,k+2)) if q!=k and step<.110):
                    del melody[k]
                    strength[k]=original_power[k]
                    continue
                weaker=[q for q in range(start,stop)
                        if q in picked and .09<=original_power[q]<.32 and q%4 and q not in melody]
                if weaker:
                    picked.remove(min(weaker,key=lambda q:original_power[q]))
                picked.add(k)
                added+=1
    runs=supported_runs(original_power,phrases,step,grade,slot)
    duets=answers(original_power,phrases,runs,step,slot,grade,style)
    anchors=arrivals(original_power,phrases,picked,slot,step,grade,runs)
    # Keep real pickups while withholding quiet filler and delayed tasks
    # from a measured breath. Existing explicit rests remain authoritative.
    picked={k for k in picked if not any(a<=time(k)<b for a,b in breaths)}
    anchors.intersection_update(picked)
    runs={k:span for k,span in runs.items()
          if not any(time(k)<b and time(k+(span[1]-1)*span[0])>=a for a,b in breaths)
          and not any(q in melody and q in picked and original_power[q]<.40
                      and (q-k)%span[0] for q in range(k+1,k+(span[1]-1)*span[0]))}
    # A complete turn needs a lead-in. Drop the last pickup only when there
    # is no time to prepare the entry; do not force an occupied hand across.
    for j,(_,size) in runs.items():
        if size==8 and j not in duets:
            picked.difference_update(i for i in range(max(0,j-math.ceil(.29/step)+1),j)
                                     if strength[i]<.82 or i%4)
    # Leave a soft decay unplayed if its only remaining events are much
    # quieter than a clear final attack. Preserve deliberate quiet codas.
    if picked and energy_db:
        final=max(picked)
        tail=[j for j in sorted(picked) if (final-j)*step<1.35 and strength[j]>=.74]
        if tail:
            accent=tail[-1]
            after=[j for j in picked if j>accent]
            if after and max(strength[j] for j in after)<.78*strength[accent] and max(
                    volume[j] for j in after)<volume[accent]-3:
                picked.difference_update(after)
                anchors.difference_update(after)
                runs={j:span for j,span in runs.items() if j+span[0]*(span[1]-1)<=accent}
    # Leave room for sustained responses. A pair on every
    # bar line otherwise cancels the response of the sustained voice.
    anchors={k for k in anchors if section[k]["bright"]<.68 or section[k]["drive"]>.63}
    if slot==6:
        anchors={k for k in anchors if k%8 or section[k]["rise"]>.12}
    if style=="flow" and slot>=4:
        anchors={k for k in anchors if section[k]["drive"]>.72 or section[k]["rise"]>.2}
    # Protect an audible entrance without blanking genuine pickups.
    # Soft passages keep the tune, with fewer sustained tasks for the hands.
    anchors={k for k in anchors if section[k]["role"]!="build" or strength[k]>=.85 and k%8==0}
    lifts=set()
    if slot in (4,5,6):
        for p in phrases:
            k=p["arrival"]
            if k is None or k not in picked or any(
                    j-3<=k<=j+stride*(size-1)+3 for j,(stride,size) in runs.items()):
                continue
            lifts.add(k)
            anchors={q for q in anchors if abs(q-k)*step>=.86}
            anchors.add(k)
            for q in range(max(0,k-5),k):
                if strength[q]<.34 and strength[q]<strength[k]*.55:
                    picked.discard(q)
    cells=[""]*count
    candidates=[]
    # Hands stay in separate semicircles. Track each exit, including its recovery
    # interval. During an active star only the opposite rim can receive a note.
    hands=[dict(last=-100.,pad=7,free=-100.,direction=1),dict(last=-100.,pad=2,free=-100.,direction=-1)]
    # Short per-hand histories include the exit, not the head, of a slide.
    histories=[[],[]]
    last_pair=last_long=last_touch=last_accent=-100.
    last_h=0
    streak=0
    skip=0
    max_hit=max(picked,default=-1)
    def lane(h):
        return 5 if h==0 else 1
    def put(h,pad,k,end=None,delay=0):
        t=time(k if end is None else end)
        lane_min=lane(h)
        # Commit direction only on an actual strike, never when evaluating an
        # unused alternative for the free hand.
        if pad in (lane_min,lane_min+3):
            hands[h]["direction"]=1 if pad==lane_min else -1
        elif abs(hands[h]["pad"]-pad)==1:
            hands[h]["direction"]=pad-hands[h]["pad"]
        history=histories[h]
        if t-hands[h]["last"]>.65 or (end is not None and end>k):
            history.clear()
        history.append(pad)
        del history[:-16]
        hands[h].update(last=t,pad=pad,free=t+delay,carried=end is not None and end>k)
    def fits(h,pad,k):
        hand=hands[h]
        t=time(k)
        span=abs(hand["pad"]-pad)
        delta=min(span,8-span)
        lower=max(recovery,.215 if delta==0 else .23 if delta==2 else .29 if delta>=3 else 0)
        if hand.get("carried") and delta>=2:
            lower=max(lower,.39 if easy_reach else .33)
        elif easy_reach and delta>=2:
            lower=max(lower,.33 if delta==2 else .38)
        return t>=hand["free"]-1e-8 and t-hand["last"]>=lower-1e-8
    def strong_input(k):
        return k in picked and original_power[k]>=.82

    def can_reach(h,k):
        return any(fits(h,pad,k) for pad in range(lane(h),lane(h)+4))

    def leaves_accent_hand(k,end,cooldown,h):
        # Include the time to lift and reposition after a long action.
        until=min(count,end+math.ceil(cooldown/step-1e-8))
        accents=[q for q in range(k+1,until) if strong_input(q)]
        return (not accents or (can_reach(1-h,accents[0]) and
                all((b-a)*step>=recovery-1e-8 for a,b in zip(accents,accents[1:]))))

    def position(h,k,ph):
        hand=hands[h]
        lo=lane(h)
        delta=time(k)-hand["last"]
        if delta>.55:
            # Sparse returns follow the local change in brightness. Do not
            # teleport to the same start pad after every intervening rest.
            if hand["last"]>=0 and ph["drive"]<.4:
                direction=1 if colour[k]>colour[max(0,k-4)]+3 else hand["direction"]
                dest=hand["pad"]+direction
                if dest not in range(lo,lo+4):
                    dest=hand["pad"]-direction
            else:
                dest=lo+((ph["motif"]+h+(slot==6))%4)
        else:
            dest=hand["pad"]+hand["direction"]
            if not lo<=dest<lo+4:
                dest=hand["pad"]-hand["direction"]
        if k in melody:
            direction=melody[k] if h==0 else -melody[k]
            neighbour=hand["pad"]+direction
            if lo<=neighbour<lo+4 and fits(h,neighbour,k):
                dest=neighbour
        # Keep fast sweeps intact. At a phrase entrance or a clear accent
        # allow a two-pad move only with preparation time. A hand with no
        # room to travel can turn back early instead of bouncing at the rim.
        history=histories[h]
        if len(history)<2 or not fits(h,dest,k):
            return dest
        line=history+[dest]
        repeating=any(line[-2*n:-n]==line[-n:] for n in range(2,min(8,len(line)//2)+1)
                      if len(line)>=max(8,2*n))
        peak=(strength[k]>=.50 and strength[k]>=1.12*max(strength[max(0,k-3):k],default=0))
        opening=k-ph["a"] in (0,16) and strength[k]>=.45
        origin=hand["pad"]
        across=origin+(2 if origin<=lo+1 else -2)
        entering_run=any(q in runs for q in range(k+1,k+1+math.ceil(.25/step)))
        if (not repeating and not entering_run and delta>=max(.31,recovery+.045)
                and (repeating or opening or peak)
                and fits(h,across,k) and across!=history[-2]):
            return across
        if repeating:
            reverse=2*origin-dest
            if lo<=reverse<lo+4 and fits(h,reverse,k):
                return reverse
            if delta>=max(.30,recovery) and origin!=history[-2] and fits(h,origin,k):
                return origin
        return dest
    def sustained(k,n):
        if not energy_db or k+n>=count:
            return False
        a,b=round(time(k)*100),round(time(k+n)*100)
        mid=energy_db[a+6:b]
        floor=max(-54,max(energy_db[a:a+7],default=-90)-20)
        return (bool(mid) and sum(v>=floor for v in mid)>=.64*len(mid)
                and not any(time(k)<y and time(k+n)>=x for x,y in (*breaks,*breaths)))

    def release(k, airy, h):
        # A release can answer a fresh onset or the decay of this sound.
        # Test each candidate against the scheduled accent and sweep entrances.
        options=[]
        for n in ((4,6,8,12) if slot<=3 else (2,3,4,6,8,12)):
            j=k+n
            if j>=count or n*step<.225 or n*step>1.65 or time(j)+.25>=duration:
                continue
            if any(q in runs or q in anchors for q in range(k+1,j+math.ceil(.27/step))):
                continue
            if not leaves_accent_hand(k,j,.235,h):
                continue
            if not sustained(k,n):
                continue
            index=round(time(j)*100)
            before,after=energy_db[index-8:index],energy_db[index:index+8]
            drop=(sum(before)-sum(after))/8 if len(before)==len(after)==8 else 0
            onset=strength[j]
            if drop<1.25 and onset<.45:
                continue
            if style=="rhythm" and drop<2 and (k%8 or onset<.65):
                continue
            weight=min(max(0,drop)/6,1)+onset+.12*(n%4==0)
            # Avoid a long carry through several independent accents.
            weight-=.16*sum(strength[q]>.58 for q in range(k+1,j))
            weight-=.045*abs(n-(8 if airy else 4))
            options.append((weight,n))
        return max(options,default=(0,0))[1]

    prior_lines={}
    def paths(kind,flip,k,stride,size,ph):
        start=ph["a"]
        previous=prior_lines.get(kind)
        alt={"parallel":[[5,1,6,2,7,3,8,4]]+([[6,1,7,2,8,3]] if size==6 else []),
             "open":[[7,2,6,3,5,4,6,3],[6,3,7,2,8,1,7,2]],
             "weave":[[7,2,8,3,1,4,8,3],[8,3,1,4,8,3,7,2],[7,3,8,4,1,3,8,2]]}
        end=k+(size-1)*stride
        next_hit=next((q for q in range(end+1,min(count,end+9)) if q in picked),None)
        ranked=[]
        for pattern in alt[kind]:
            for lower in (False,True):
                line=[(5-z if z<=4 else 13-z) if lower else z for z in pattern[:size]]
                for mirror in (flip,not flip):
                    seq=[(j%2^int(mirror),9-z if mirror else z) for j,z in enumerate(line)]
                    if not all(fits(h,z,k+j*stride) for j,(h,z) in enumerate(seq[:2])):
                        continue
                    # Choose which accent gets the widest motion. A recurring
                    # rhythm may keep its contour. Unrelated ones need not.
                    cost=.30*(mirror!=flip)
                    for j,(h,z) in enumerate(seq[:2]):
                        free=time(k+j*stride)-hands[h]["last"]
                        if free<.5:
                            cost+=.18*abs(z-hands[h]["pad"])/free
                    if kind=="weave":
                        loan=next(j for j,(h,z) in enumerate(seq) if int(z<=4)!=h)
                        cost-=.55*strength[k+loan*stride]
                    if next_hit is not None and (next_hit-end)*step<.2:
                        h,z=seq[-2]
                        if z in (1,4,5,8):
                            cost+=.27
                    if previous:
                        related=ph["echo"] is not None and phrases[ph["echo"]]["a"]==previous[0]
                        if seq[:6]==previous[1][:6]:
                            cost+=-.5 if related else 1.45
                    # A bright entrance favours the upper part of the ring.
                    cost+=.14*(lower==(colour[k]>colour[end]))
                    ranked.append((cost,seq))
        if ranked:
            seq=min(ranked,key=lambda item:item[0])[1]
            prior_lines[kind]=start,seq
            yield seq

    recent_holds=[]
    def remember(kind,a,b):
        section[a].setdefault("figures",[]).append((kind,a,b))

    for k,power in enumerate(strength):
        if k<skip or (k not in picked and k not in runs):
            continue
        ph=section[k]
        drive=ph["drive"]
        motif=ph["motif"]
        t=time(k)
        local=k-ph["a"]
        energetic=drive>=.63
        tone=ph["voices"][local]
        if k in runs:
            stride,size=runs[k]
            if k in duets:
                kind,flip=duets[k]
                # Left and right travel in staggered time. In the hardest
                # figure the left borrows 1 only while the right is at 3/4.
                for sequence in paths(kind,flip,k,stride,size,ph):
                    for j,(h,pad) in enumerate(sequence):
                        idx=k+j*stride
                        cells[idx]="LR"[h]+":"+str(pad)
                        put(h,pad,idx,delay=.16)
                    remember(kind,k,k+(size-1)*stride)
                    skip=k+(size-1)*stride+1
                    last_h,streak=h,1
                    break
                if skip>k:
                    last_touch=t
                    continue
                # A blocked entry falls through to ordinary notes, never
                # reinterpret a six-note exchange as a single-hand sweep.
            else:
                order=(1,2,3,4,5,6,7,8) if (motif+slot)%2 else (8,7,6,5,4,3,2,1)
                if size==4 and last_h==int(order[0]<=4):
                    order=order[4:]
                order=order[:size]
                # Try starting from either end so a just-released hand
                # can enter the sweep from its actual landing key.
                order=next((route for route in (order,order[::-1])
                            if all(fits(int(pad<=4),pad,k+j*stride)
                                   for j,pad in enumerate(route) if j in (0,4))), ())
                end_run=k+(size-1)*stride
                between=[q for q in range(k+1,end_run) if (q-k)%stride]
                needed=[q for q in between if strong_input(q)]
                reply=None
                if order and size==4 and slot in (5,6) and (grade is None or grade>=13):
                    other=1-int(order[0]<=4)
                    choices=needed or [q for q in between if strength[q]>=.80 and
                                        strength[q]>=max(strength[q-1],strength[q+1])*.84]
                    if len(needed)<=1:
                        for q in sorted(choices,key=lambda q:-strength[q]):
                            preferred=position(other,q,section[q])
                            inner=sorted(range(lane(other)+1,lane(other)+3),
                                         key=lambda pad:abs(preferred-pad))
                            pad=next((pad for pad in inner if fits(other,pad,q)),None)
                            if pad is not None:
                                reply=(q,other,pad)
                                break
                # If the response cannot cover a real offbeat, keep the rhythm
                # in ordinary single notes instead of compressing it to a sweep.
                if order and (not needed or reply):
                    for j,pad in enumerate(order):
                        h=int(pad<=4)
                        cells[k+j*stride]="LR"[h]+":"+str(pad)
                        put(h,pad,k+j*stride,delay=.15)
                    if reply:
                        q,other,pad=reply
                        cells[q]="LR"[other]+":"+str(pad)
                        put(other,pad,q,delay=.17)
                        remember("sweep_answer",k,end_run)
                    skip=end_run+1
                    last_h,streak=h,4
                    continue
        if k not in picked:
            continue
        nearby_accents=[q for q in range(k+1,min(count,k+math.ceil(recovery/step-1e-8)))
                        if strong_input(q)]
        # Give both hands room before a reserved arrival if this is a light pickup.
        upcoming=next((j for j in range(k+1,min(count,k+17)) if j in anchors),None)
        if upcoming is not None and (upcoming-k)*step<max(recovery,.16) and not strong_input(k):
            continue
        # Repeated figures start on the same side. Keep neighbouring attacks
        # together, and switch hands when spacing or the next task requires it.
        span=(2,3,2,4,3,2)[motif]
        if local<3 or t-max(h["last"] for h in hands)>.65:
            lead=(motif+int(slot==6))%2
        else:
            lead=last_h if streak<span else 1-last_h
        if tone in ("low","high") and (local<3 or power>=.62 or k%4):
            # Follow a contrasting pair of timbres with separate hands,
            # letting the phrase decide which hand introduces it.
            pair=ph["voices"]
            if "high" in pair and "low" in pair:
                lead=(motif%2)^int(tone=="high")
        # On a coherent reprise, let the player recognise the entry before
        # developing a new ending. Never borrow a head or a held task.
        echo_pad=None
        if ph["echo"] is not None and ph["match_size"]>=2 and local<12 and power>=.48:
            source=phrases[ph["echo"]]
            old=cells[source["a"]+local]
            match=re.fullmatch(r"([LR]):([1-8])b?",old)
            if match:
                hand=int(match[1]=="R")
                origin=int(match[2])
                old_tone=source["voices"][local]
                if {old_tone,tone}=={"low","high"}:
                    hand,origin=1-hand,9-origin
                route=histories[hand]+[origin]
                repeats=any(route[-2*n:-n]==route[-n:] for n in range(2,min(8,len(route)//2)+1)
                            if len(route)>=max(8,2*n))
                if (not repeats and lane(hand)<=origin<lane(hand)+4 and fits(hand,origin,k)
                        and (abs(origin-hands[hand]["pad"])<=1 or t-hands[hand]["last"]>=.33)):
                    lead,echo_pad=hand,origin
        ready=[]
        for h in (lead,1-lead):
            pad=echo_pad if h==lead and echo_pad is not None else position(h,k,ph)
            if not fits(h,pad,k) and hands[h].get("carried"):
                # After a release, aim closer before moving to the next beat.
                origin=hands[h]["pad"]
                nearby=[z for z in range(lane(h),lane(h)+4) if abs(z-origin)<=1 and fits(h,z,k)]
                if nearby:
                    pad=min(nearby,key=lambda z:(abs(z-pad),z==origin))
            if fits(h,pad,k):
                ready.append((h,pad))
        if not ready:
            continue
        if nearby_accents:
            next_beat=nearby_accents[0]
            reserves=[choice for choice in ready if can_reach(1-choice[0],next_beat)]
            if reserves:
                ready=reserves
            elif original_power[next_beat]>=original_power[k]+.08:
                continue
        h,pad=ready[0]
        label="LR"[h]+":"
        token=label+str(pad)
        end,exit_pad,delay=k,pad,0.
        near=max(strength[max(0,k-4):k]+strength[k+1:k+5],default=0)
        strong=power>=.50 and (power>=near*.95 or power>=.8)
        down=k%4==0
        cadence=local in (0,12,16,24,28)
        long_gap=t-last_long
        carry=any(t<x["free"] for x in hands)
        future=[j for j in range(k+1,min(count,k+9)) if j in picked]
        # Start and finish movements on the beat grid. Keep fast songs by
        # lengthening travel in subdivisions rather than banning all slides.
        travel=4 if step>=.082 else 6 if step>=.057 else 8
        length=4+travel
        if (ph["echo"] is not None and slot>=5) or (slot==6 and ph["bright"]<.38):
            travel+=2
            length+=2
        # A sustained change of colour or a returning phrase can take a
        # longer route. Budget it before reserving either hand, even if the
        # final pass later keeps a simple arc to clear another input.
        if (slot in (5,6) and style!="rhythm" and not no_slides and
                (grade is None or grade>=13) and k+length<count and
                (ph["echo"] is not None or abs(colour[k+4]-colour[k+length-1])>=4)):
            longer=max(travel,2*math.ceil(.54/(2*step)))
            if sustained(k,4+longer):
                travel=longer
                length=4+longer
        room=duration-t
        next_run=any(j in runs for j in range(k+1,min(count,k+length+1)))
        airy=drive<.38
        light=ph["role"] in ("light","build")
        long_ok=(slot>=3 and not carry and not next_run and power>=.30 and
                 (down or (slot>=5 and k%2==0 and strong)) and
                 long_gap>=(1.75 if slot==3 else 1.25 if slot==4 or (grade and grade<13) else .90))
        if light:
            # Leave time after a release, even in a quiet but sustained mix.
            long_ok=long_ok and t-max(hand["free"] for hand in hands)>=.18 and long_gap>=max(1.65,step*24)
        wants_slide=(not no_slides and slot>=4 and long_ok and room>length*step+.28
                     and (cadence or strong or slot==7) and sustained(k,length)
                     and (style!="rhythm" or cadence and long_gap>2.4))
        occupied_until=k+length+math.ceil(.265/step-1e-8)
        if wants_slide and not leaves_accent_hand(k,k+length,.265,h):
            wants_slide=False
        consider_hold=(long_ok and (airy or not future or slot==3 or local%16 in (4,12) or
                                    (ph["bright"]<.5 and not strong)))
        hold_length=release(k,airy,h) if consider_hold else 0
        wants_hold=bool(hold_length)
        # BASIC introduces a single straight line. ADVANCED can answer
        # a HOLD with a short arc. Give both the entire movement to read.
        solo=False
        if slot in (2,3) and style=="flow" and not no_slides:
            basic=slot==2
            guard=.48 if basic else .35
            spacing_s=max(5,step*48) if basic else max(2,step*16)
            if ((grade is None or grade>=(5 if basic else 7)) and
                    k%(8 if basic else 4)==0 and power>=.5 and long_gap>=spacing_s and
                    drive<(.57 if basic else .72) and not carry and
                    t-max(x["last"] for x in hands)>=guard-.06):
                travel=max(8 if basic else 4, 4*math.ceil((.85 if basic else .60)/(4*step)))
                length=4+travel
                resume=k+length+math.ceil(guard/step)
                solo=(room>length*step+guard and resume<=max_hit and sustained(k,length)
                      and not any(strength[j]>.86 or j in anchors for j in range(k+1,resume)))
                wants_slide=solo
        quiet_change=k in melody and original_power[k]<.40
        if quiet_change or (echo_pad is not None and k not in anchors):
            wants_slide=wants_hold=False
        if tone=="high" and not down and style!="flow" and slot>=4:
            wants_slide=wants_hold=False
        if k==max_hit:
            wants_slide=wants_hold=False
        if upcoming is not None:
            if (upcoming-k-length)*step<.27:
                wants_slide=False
        if k in anchors and len(ready)==2 and not (ph["rise"]>.22 and local==0 and wants_slide
                                                    and (k not in lifts or style=="flow")):
            wants_slide=wants_hold=False
        if wants_slide and (not wants_hold or (local%16==0 and not airy) or style=="flow" or (slot==6 and ph["bright"]<.45)):
            end=k+length
            lo=lane(h)
            dist=3 if pad in (lo,lo+3) and travel*step>=.43 and motif%2 else 2
            exit_pad=pad+dist if pad<=lo+1 else pad-dist
            # A short outside arc and a chord never need the opposite half.
            arc=(ph["bright"]>.52) ^ (ph["echo"] is not None) ^ (slot==6)
            if solo:
                exit_pad=pad+(2 if pad<=lo+1 else -2)
                skip=resume
            shape="^" if arc and slot!=2 else "-"
            token+=shape+str(exit_pad)+f"[16:{travel}]"
            delay=.265
            last_long=t
            # A sustained pair of strong arrivals can open both hands. Keep
            # two arcs on opposite outer rims and leave the exit free.
            if (slot>=5 and len(ready)==2 and local in ((0,16) if slot==6 else (0,)) and power>.72 and
                    (ph["rise"]>.18 or ph["echo"] is not None) and t-last_pair>1.1 and
                    not any(q in picked and original_power[q]>=.80
                            for q in range(k+1,min(count,occupied_until)))):
                other,pad2=ready[1]
                target=pad2+(2 if pad2<=lane(other)+1 else -2)
                token+="/"+"LR"[other]+":"+str(pad2)+"^"+str(target)+f"[16:{travel}]"
                put(other,target,k,end,delay)
                last_pair=t
            elif slot in (5,6) and style!="rhythm" and (grade is None or grade>=13):
                candidates.append((k,pad,exit_pad,travel,ph["echo"] is not None))
        elif wants_hold:
            length=hold_length
            token+=f"h[16:{length}]"
            end=k+length
            # Develop a repeated held pulse with one short answering voice.
            if (slot in (4,5,6) and len(recent_holds)>=2 and length>=4 and
                all(n==length and (k-j)*step<=7 for j,n in recent_holds[-2:]) and
                any(p["drive"]>drive+.13 for p in phrases if end<=p["a"]<end+48)):
                accents=[q for q in range(k+1,end) if strength[q]>=.72 and
                         (end-q)*step>=max(.235,recovery)]
                if accents:
                    picked.add(max(accents,key=lambda q:strength[q]))
            recent_holds.append((k,length))
            delay=.235
            last_long=t
        elif (not quiet_change and not nearby_accents and slot>=3 and len(ready)==2 and not carry and drive>=.30 and (not light or k in anchors) and
              (k in anchors or (strong and power>near*1.1 and tone!="high") or (cadence and tone!="high" and power>.41 and (grade is None or grade>=13))) and (k in anchors or down or (slot>=5 and k%2==0)) and
              t-last_pair>=(1.7 if slot==3 else .99 if slot==4 else 1.1 if grade and grade<13 else .53)):
            other,pad2=ready[1]
            if (k in lifts or strong and cadence) and slot>=4 and t-last_accent>4 and (energetic or ph["rise"]>.2):
                token+="b"
                last_accent=t
            token+="/"+"LR"[other]+":"+str(pad2)
            put(other,pad2,k)
            last_pair=t
        elif (not quiet_change and k!=max_hit and slot>=3 and not carry and (upcoming is None or (upcoming-k)*step>.27) and t-last_touch>(.85 if slot!=7 else .48)
              and t-hands[h]["last"]>=.25 and (airy or (ph["bright"]>.55 and k%4!=0) or (tone=="high" and not down) or slot==7)
              and (not energetic or power<.72) and tone!="low" and (slot>=4 or k%4==0)
              and leaves_accent_hand(k,k,.255,h)):
            token=label+"B"+str(pad)
            delay=.255
            last_touch=t
        elif slot>=4 and strong and cadence and not carry and t-last_accent>4:
            token+="b"
            last_accent=t
        put(h,exit_pad,k,end,delay)
        cells[k]=token
        streak=streak+1 if h==last_h else 1
        last_h=h
    contour(cells,candidates,strength,colour,step)
    if not any(cells):
        raise ValueError(NAMES[slot]+" 没有足够的对齐起音，请核对拍速和拍点。")
    cells.extend([""]*(4+math.ceil(rest/step)))
    body="("+str(bpm)+"){16}\n"+"\n".join(",".join(cells[i:i+16])+"," for i in range(0,len(cells),16))+"\nE"
    return body,phrases,melody,breaths


def section_evidence(events, start, end):
    """Keep moving time and actual free time separate. Include incoming tasks."""
    heads={e['cell']:e['start'] for e in events if e['kind']=='head'}
    hits=Counter()
    spans=[]
    seconds=0.
    for e in events:
        a,b=e["start"],e["end"]
        if a>=end-1e-8:
            if e["kind"]!="slide" or heads.get(e["cell"],a)>=end:
                continue
        if e["kind"]!="slide" and a>=start-1e-8:
            hits[e["cell"]]+=1
        if b>=start:
            seconds+=max(0,min(end,b)-max(start,a))
        # Reserve the whole wait for a head, even if it started in the
        # previous window. A point hit also splits a gap.
        if e["kind"]=="slide":
            a=heads.get(e["cell"],a)
        if b>=start:
            spans.append((max(start,a),min(end,b)))
    cursor=start
    gap=0.
    for a,b in sorted(spans):
        gap=max(gap,a-cursor)
        cursor=max(cursor,b)
    return dict(start=round(start,5),end=round(end,5),inputs=len(hits),
                pairs=sum(n>=2 for n in hits.values()),hand_seconds=round(seconds,3),
                free_s=round(max(gap,end-cursor),3))


def describe_figures(profile, events, phrases, first, step, locked=None, inherited=()):
    """Only show figures that survived edits at both sides of a locked excerpt."""
    by_cell={}
    for e in events:
        if e["kind"]!="slide":
            by_cell.setdefault(e["cell"]-1,[]).append(e)
    rows=list(inherited)
    for ph in phrases:
        for kind,a,b in ph.get("figures",[]):
            begin,finish=first+a*step,first+b*step
            if locked and begin<locked["end"]-1e-6 and finish>=locked["start"]-1e-6:
                continue
            hits=[e for j in range(a,b+1) for e in by_cell.get(j,())]
            if len(hits)<(5 if kind=="sweep_answer" else 6):
                continue
            tones=[ph["voices"][e["cell"]-1-ph["a"]] for e in hits]
            rows.append(dict(kind=kind,start=round(begin,5),end=round(finish,5),
                low=tones.count("low"),high=tones.count("high"),
                hands=[e["hand"]+e["pad"] for e in hits]))
    # A sustained action gets a genuine answer only if two or more strike
    # instants from the other hand occur before the release.
    active=[]
    for e in events:
        active=[pair for pair in active if pair[0]["end"]>e["start"]+1e-7]
        if e["kind"]=="hold":
            active.append((e,[]))
        elif e["kind"]=="tap":
            for hold,reply in active:
                if hold["hand"]!=e["hand"] and e["start"]>hold["start"]+1e-7:
                    reply.append(e)
                    if len(reply)==2:
                        rows.append(dict(kind="hold_answer",start=round(hold["start"],5),
                            end=round(hold["end"],5),hands=[hold["hand"]+hold["pad"]+"h"]+
                            [note["hand"]+note["pad"] for note in reply]))
    profile["figures"]=sorted(rows,key=lambda row:row["start"])
    profile["tone_counts"]=dict(Counter(ph["voices"][k-ph["a"]] for ph in phrases
        for k in range(ph["a"],ph["b"]) if k in by_cell and ph["voices"][k-ph["a"]]))


def describe_sections(profile, events, phrases, first, step):
    """Find audible contrasts and coherent returns in the actual finished draft."""
    hits={e["cell"]-1 for e in events if e["kind"]!="slide"}
    def time(k):
        return first+k*step
    full=[p for p in phrases if p["b"]-p["a"]==32]
    rises=[]
    for i in range(2,len(full)-1):
        left,right=full[i-2:i],full[i:i+2]
        lift=sum(p["drive"] for p in right)/2-sum(p["drive"] for p in left)/2
        if lift<.18 or min(p["drive"] for p in right)<.52:
            continue
        if not all(any(k in hits for k in range(p["a"],p["b"])) for p in left+right):
            continue
        rises.append((lift,left[0]["a"],right[0]["a"]))
    if rises:
        _,a,b=max(rises)
        profile["lift_pair"]=[section_evidence(events,time(j),time(j+64)) for j in (a,b)]

    options=[]
    for p in phrases:
        if p["echo"] is None or p["match_part"]:
            continue
        a=phrases[p["echo"]]["a"]
        b=p["a"]
        n=p["match_size"]
        # Drop windows where the assembled chart no longer articulates the
        # suggested rhythm (including user-specified silent intervals).
        for i in range(n):
            x,y=a+32*i,b+32*i
            common=sum(x+j in hits and y+j in hits for j in range(32))
            union=sum(x+j in hits or y+j in hits for j in range(32))
            if common<3 or common<.3*union:
                break
        else:
            options.append((n,p["similarity"],a,b))
    if not options:
        return
    n,_,a,b=max(options)
    def span(k):
        return time(k)-1e-8,time(k+32*n)-1e-8
    comparison=compare_phrases(events,span(a),span(b))
    profile["return_pair"]=[round(time(k),4) for k in (a,b)]
    profile["return_beats"]=8*n
    profile["return_seconds"]=round(step*32*n,6)
    profile["return_counts"]={key.removesuffix("_offsets_s"):len(values)
                              for key,values in comparison.items()}


def trial_window(mode, requested, first, step, duration, attacks, db, colour, breaks):
    # One timing authority for CLI and browser. Keep the original audio clock.
    count=math.ceil((duration-first)/step-1e-9)
    if mode=="auto":
        power,_,_,_,phrases=listen(attacks,db,colour,first,step,count)
        for k in range(count):
            if any(a<=first+step*k<b for a,b in breaks):
                power[k]=0.
        dynamics(phrases,power)
        k=preview_origin(power,phrases,count)
    elif mode=="start":
        k=0
    elif mode=="custom":
        t=scalar(requested,0,duration)
        k=4*max(0,math.ceil((t-first)/(4*step)-1e-7))
    else:
        raise ValueError("请选择有效的试写范围。")
    start=round(first+step*k,6)
    end=min(duration,start+step*128)
    if end-start<4:
        raise ValueError("这里已接近曲尾，请把试写起点往前移。")
    return start,end


def keep_excerpt(body, first, step, preview, slot, limit):
    """Join two internally generated 16th grids. Keep both hands and all rests."""
    span = preview["trial"]
    draft = preview["drafts"][str(slot)]
    # Only consume the output from our own generator, never imported notation.
    def split(text):
        return [token.strip() for token in text.rsplit("{16}",1)[1].strip().split(",")[:-1]]
    cells, chosen = split(body), split(draft)
    at = round((span["start"]-first)/step)
    # A clipped trial can include a final partial beat, and its end rest may
    # coincide with the full song's end rest.
    size = min(128, math.ceil((limit-first)/step-1e-9)-at)
    if at < 0 or size <= 0 or abs(first+at*step-span["start"])>1e-6:
        raise ValueError("试写段与整曲拍网不一致，请用相同的正拍重新试写。")
    selected = run(draft,draft=True)[0]["events"]
    if max(e["cell"] for e in selected)>size:
        raise ValueError("锁定段进入了整曲结尾留白，请把试写起点前移。")
    left = min(e["start"] for e in selected)
    right = max(e["end"] for e in selected)
    # Do not cut a long action in half, including a star's one-beat wait.
    margin = max(.36, PROFILES[slot][1])
    original = run(body,draft=True)[0]["events"]
    removed=set()
    for e in original:
        i=e["cell"]-1
        if ((i<at and (first+e["end"]>=first+at*step-1e-7 or first+e["end"]>left-margin+1e-6))
                or (i>=at+size and first+e["start"]<right+margin-1e-6)):
            removed.add(i)
    for i in removed:
        cells[i]=""
    cells[at:at+size]=chosen[:size]
    return body.split("{16}",1)[0]+"{16}\n"+"\n".join(
        ",".join(cells[i:i+16])+"," for i in range(0,len(cells),16))+"\nE", len(removed)


def generate(data, *, compare_guard=True):
    duration = scalar(data.get("duration"),5,900)
    bpm = round(scalar(data.get("bpm"),30,360),4)
    anchor = scalar(data.get("anchor"),0,duration)
    first = round(anchor % (60/bpm),6)
    if first >= 60/bpm-1e-6:
        first = 0.
    attacks, slots = data.get("attacks"),data.get("slots")
    if not isinstance(attacks,list) or not 8<=len(attacks)<=20000:
        raise ValueError("清晰起音不足或数量异常，请换用节拍清晰的音频。")
    if not all(isinstance(x,list) and len(x)==2 for x in attacks):
        raise ValueError("无效的起音数据。")
    attacks = [(scalar(t,0,duration),scalar(v,0,1)) for t,v in attacks]
    if (not isinstance(slots,list) or not slots or len(slots)>7 or
            not all(type(s) is int and s in NAMES for s in slots) or len(set(slots))!=len(slots)):
        raise ValueError("请选择有效的目标难度。")
    energy_db = data.get("energy_db",[])
    if not isinstance(energy_db,list) or len(energy_db)>90001:
        raise ValueError("无效的响度数据。")
    for v in energy_db:
        scalar(v,-120,30)
    rest = scalar(data.get("end_rest",0),0,duration)
    stop = duration-rest
    no_slides = data.get("no_slides",False)
    if type(no_slides) is not bool or stop-first < 4:
        raise ValueError("请给起稿留出至少四秒，并检查禁用滑星选项。")
    brightness=data.get("brightness",[])
    if not isinstance(brightness,list) or len(brightness)>90001:
        raise ValueError("无效的音色数据。")
    for v in brightness:
        scalar(v,-60,6)
    bands=data.get("band_attacks",[])
    if (not isinstance(bands,list) or len(bands)>20000 or
        any(not isinstance(row,list) or len(row)!=4 or type(row[0]) is not int
            or not 0<=row[0]<=90000 or any(type(v) is not int or not -60<=v<=72 for v in row[1:])
            for row in bands)):
        raise ValueError("无效的分频起音数据。")
    pitch=data.get("pitch_frames",[])
    if (not isinstance(pitch,list) or len(pitch)>45000 or
        any(not isinstance(row,list) or len(row)!=2 or type(row[0]) is not int
            or not 0<=row[0]<=90000 or type(row[1]) is not int or not 45<=row[1]<=86
            for row in pitch) or any(a[0]>=b[0] for a,b in zip(pitch,pitch[1:]))):
        raise ValueError("无效的持续音高数据。")
    changes=melodic_changes(pitch)
    easy_reach=data.get("easy_reach",False)
    if type(easy_reach) is not bool:
        raise ValueError("复盘应用选项无效。")
    style=data.get("style","balanced")
    if style not in ("balanced","flow","rhythm"):
        raise ValueError("请选择可用的手感。")
    breaks=data.get("rests",[])
    if (not isinstance(breaks,list) or len(breaks)>32 or
        any(not isinstance(x,list) or len(x)!=2 or not 0<=scalar(x[0],0,duration)<scalar(x[1],0,duration)<=duration for x in breaks)):
        raise ValueError("留白需要有效的起止秒数。")
    trial=data.get("trial","full")
    trial_info=None
    preview=None
    if data.get("extend",False):
        if data["extend"] is not True or trial=="full":
            raise ValueError("请先选择要保留的试写段。")
        preview=generate(dict(data,extend=False),compare_guard=False)
        if data.get("expected",preview["text"])!=preview["text"]:
            raise ValueError("试写内容或设置已变化，未覆盖原稿。请先重新核对试写段。")
        trial="full"
    if trial!="full":
        # End rest belongs to the original recording, never the middle of a locked phrase.
        window_limit=stop if trial=="auto" else duration
        first,duration=trial_window(trial,data.get("start_s"),first,15/bpm,window_limit,
                                    attacks,energy_db,brightness,breaks)
        stop=min(stop,duration)
        rest=duration-stop
        if stop-first<4:
            raise ValueError("扣除结尾留白后，试写段需要至少四秒。")
        # Keep transients just before the downbeat under the same tolerance as listen().
        attacks=[(t,v) for t,v in attacks if first-min(.062,.49*15/bpm)<=t<stop]
        if len(attacks)<8:
            raise ValueError("这一段的起音太少，请选自动代表段或调整起点。")
        trial_info=dict(start=first,end=round(duration,6),beats=round((duration-first)*bpm/60,3))
    levels = data.get("levels",{})
    if not isinstance(levels,dict):
        raise ValueError("请检查目标等级。")
    title = re.sub(r"[\x00-\x1f&\u2028\u2029]"," ",str(data.get("title","")))[:120].strip() or "Untitled"
    header = f"&title={title}\n&first={first:.6f}\n&des=maimai-charting (draft)\n"
    parts, reports, drafts = [],[],{}
    for slot in sorted(slots):
        level = str(levels.get(str(slot),""))
        if level and not re.fullmatch(r"(?:[1-9]|1[0-5])\+?",level):
            raise ValueError("等级需为 1 至 15 或带 + 的整数。")
        prefix = f"&lv_{slot}={level}\n&inote_{slot}=\n"
        body,phrases,melody,breaths=arrange(slot,bpm,first,stop,[(t,p) for t,p in attacks if t<stop],
                             energy_db,level,no_slides,rest,brightness,style,breaks,bands,changes,easy_reach)
        if preview:
            body,removed=keep_excerpt(body,first,15/bpm,preview,slot,stop)
        draft = header+prefix+body+"\n"
        report,plain = run(draft,draft=True)
        if blocks_export(report) or report["last_action"]>=stop or (no_slides and any(e["kind"]=="slide" for e in report["events"])):
            raise ValueError(NAMES[slot]+" 手顺或收尾检查未通过，已停止导出。")
        for a,b in breaks:
            if any(a<=e["start"]<b or e["start"]<a<e["end"] for e in report["events"]):
                raise ValueError("留白区间仍有动作，已停止导出。")
        stats = Counter(e["kind"] for e in report["events"])
        profile = report["experience"]
        if preview:
            profile["trimmed_boundary_cells"]=removed
        if trial_info:
            profile["trial_start"]=first
            profile["trial_end"]=trial_info["end"]
        profile["timeline"] = [[round(e["start"],5),round(e["end"],5),e["hand"],
                                 e["kind"],e["pad"],e.get("target",""),e.get("parts",[])] for e in report["events"]]
        prior=next((row["experience"]["figures"] for row in preview["reports"]
                    if row["slot"]==slot),[]) if preview else []
        describe_figures(profile,report["events"],phrases,first,15/bpm,
                         preview["trial"] if preview else None,
                         (x for x in prior if x["kind"]!="hold_answer"))
        events=report["events"]
        hits={e["cell"]-1 for e in events if e["kind"]!="slide"}
        covered=sorted(hits & melody.keys())
        if covered:
            profile["melodic_changes"]=[
                dict(time=round(first+k*15/bpm,5), direction=melody[k]) for k in covered]
        for a,b in sorted(breaths,key=lambda pair: -(pair[1]-pair[0])):
            span=section_evidence(events,a,b)
            if span["inputs"]==0 and span["free_s"]==round(b-a,3):
                profile["phrase_breath"]=dict(start=a,end=b)
                break
        describe_sections(profile,report["events"],phrases,first,15/bpm)
        reports.append(dict(slot=slot,counts=dict(stats),flags=len(report["flags"]),experience=profile,
                            last=round(report["last_action"],3)))
        drafts[str(slot)] = draft
        parts.append(plain[len(header):].rstrip()+"\n")
    output=dict(text=header+"\n".join(parts), reports=reports, drafts=drafts,trial=trial_info,
                kept=preview["trial"] if preview else None)
    # Recreate the same unguarded trial before extending it. This compares
    # the actual releases and notes on both sides of the preserved interval.
    if easy_reach and compare_guard:
        reference=dict(data,easy_reach=False)
        reference.pop("expected",None)
        try:
            baseline=generate(reference,compare_guard=False)
        except ValueError:
            for row in reports:
                row["experience"]["reach_review"]=dict(count=None,times=[])
            return output
        marker=f"\n({bpm}){{16}}\n"
        for row in reports:
            slot=str(row["slot"])
            left=baseline["drafts"][slot].rsplit(marker,1)[1].replace("\n","").split(",")
            right=drafts[slot].rsplit(marker,1)[1].replace("\n","").split(",")
            times=[round(first+k*15/bpm,5) for k,(a,b) in
                   enumerate(zip_longest(left,right,fillvalue="")) if a!=b and a!="E" and b!="E"]
            samples=[]
            for at in times:
                if not samples or at-samples[-1]>=6:
                    samples.append(at)
                    if len(samples)==3:
                        break
            row["experience"]["reach_review"]=dict(count=len(times),times=times[:12],samples=samples)
            if times:
                output.setdefault("baselines",{})[slot]=baseline["drafts"][slot]
    return output
