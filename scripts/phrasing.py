"""Audio-derived phrase candidates for the offline editor. No genre or voice inference."""
import math
from statistics import median


def clamp(x):
    return max(0., min(1., x))


def contrast(values):
    """Limit sensitivity to a loud intro, silence and heavily compressed masters."""
    ordered = sorted(values)
    a, b = (ordered[int((len(ordered)-1)*p)] for p in (.12, .88))
    span = max(b-a, 2)
    return [clamp(.5+(x-(a+b)/2)/span) for x in values]


def link_returns(phrases, signatures, contours=()):
    """Prefer contiguous matches at the same lag over independent best bars."""
    pairs={}
    candidates=[]
    for i,v in enumerate(signatures):
        if not v:
            continue
        for j in range(max(0,i-96),i-2):
            if not signatures[j]:
                continue
            score=sum(x*y for x,y in zip(v,signatures[j]))
            if score<=.64:
                continue
            if contours:
                common = contours[i].keys() & contours[j].keys()
                opposite = sum(contours[i][k] != contours[j][k] for k in common)
                # Shared accompaniment alone should not turn two clearly
                # opposing contours into a repeated chart motif.
                if len(common) >= 4 and opposite >= .75 * len(common):
                    continue
            pairs[i,j]=score
            size=1
            while size<min(4,i-j) and (i-size,j-size) in pairs:
                size+=1
            mean=sum(pairs[i-n,j-n] for n in range(size))/size
            candidates.append((size,mean,i-size+1,j-size+1))
    covered=set()
    for size,score,i,j in sorted(candidates,key=lambda r:(-r[0],-r[1],r[2],r[3])):
        if any(q in covered for q in range(i,i+size)):
            continue
        for k in range(size):
            phrases[i+k].update(echo=j+k,match_size=size,match_part=k,similarity=score)
            covered.add(i+k)
    for p in phrases:
        if p["echo"] is not None:
            p["motif"]=phrases[p["echo"]]["motif"]


def melodic_changes(frames):
    """Return changes within stable lines. Drop isolated and octave-jumping peaks."""
    notes = []
    start = end = pitch = None
    for at, note in frames:
        if note != pitch or at - end > 4:
            if start is not None and end - start >= 8:
                notes.append((start, end, pitch))
            start, pitch = at, note
        end = at
    if start is not None and end - start >= 8:
        notes.append((start, end, pitch))

    def changes(line):
        if len({note for _, _, note in line}) < 3:
            return []
        return [((at+prev[1])//2, 1 if note > prev[2] else -1)
                for prev, (at, _, note) in zip(line, line[1:])]

    result, line = [], []
    for at, end, note in notes:
        if line and (at - line[-1][1] > 12 or not 1 <= abs(note-line[-1][2]) <= 8):
            result.extend(changes(line))
            line = []
        line.append((at, end, note))
    return result + changes(line)


def phrase_breaths(db, strength, first, step, duration):
    """Find sustained drop-offs with space before the next clear input."""
    if not db:
        return []
    found = []
    for i in range(max(32, math.ceil(first*100)), min(len(db)-42, math.floor(duration*100)-42), 2):
        if found and i/100 - found[-1][1] < 4:
            continue
        before = median(db[i-29:i-5])
        after = median(db[i+4:i+33])
        if before < -38 or after > min(before - 11, -40):
            continue
        if sum(v <= before-8 for v in db[i+4:i+34]) < 27:
            continue
        # The quiet interval starts after the measured drop, ending before a
        # new onset or a return of energy. Retain audible weak pickups.
        start = i + 4
        while start < i + 12 and db[start] > before - 8:
            start += 1
        end = next((j for j in range(start+1, min(i+88, len(db)))
                    if db[j] > min(-36, before - 6)), min(i+88,len(db)))
        keys = range(max(0, math.ceil((start/100-first)/step)),
                     min(len(strength), math.ceil((end/100-first)/step)))
        strong = next((k for k in keys if strength[k] >= .42), None)
        if strong is not None:
            end = min(end, round((first+strong*step)*100))
        if end-start >= 30:
            found.append((start/100, min(end/100, duration)))
    return found


def listen(attacks, db, brightness, first, step, n, band_attacks=(), changes=()):
    # Keep the nearest transient. Do not synthesize hits in a silent grid cell.
    power = [0.] * n
    frames = [None] * n
    for t, weight in attacks:
        raw = (t-first)/step
        k = round(raw)
        if 0 <= k < n and abs(raw-k)*step <= min(.062,step*.49):
            value=weight*(1-.42*abs(raw-k))
            if value>power[k]:
                power[k],frames[k]=value,round(t*100)
    bands={i:(l,m,h) for i,l,m,h in band_attacks}
    volume,colour,voices=[],[],[]
    for k,frame in enumerate(frames):
        a,b=(round((first+step*j)*100) for j in (k,k+1))
        level=db[a:b]
        volume.append(median(level) if level else -18)
        raw=brightness[a:b]
        shade=median(raw) if raw else -12
        voice=None
        if frame is not None:
            # Don't let the silence after a short sound determine its timbre.
            peak=max(db[frame:frame+5],default=-120)
            valid=[brightness[j] for j in range(frame,min(frame+5,len(db),len(brightness)))
                   if db[j]>=max(-66,peak-14)]
            if valid:
                shade=median(valid)
            if frame in bands:
                lo,mid,hi=bands[frame]
                if min(lo,hi)>=5 and abs(lo-hi)<=4:
                    voice="wide"
                elif lo>=3 and lo-hi>=4 and lo>mid:
                    voice="low"
                elif hi>=3 and hi-lo>=4 and hi>mid:
                    voice="high"
                elif mid>=3 and mid-max(lo,hi)>=3:
                    voice="middle"
            if not voice and valid:
                voice="low" if shade<=-23 else "high" if shade>=-4 else None
        colour.append(shade)
        voices.append(voice)
    # Infer the strongest quarter-note grouping without changing the timing grid.
    phase = max(range(0,min(n,16),4),key=lambda j:sum(power[j::16]))
    starts = ([0] if phase else [])+list(range(phase,n,32))
    windows = list(zip(starts,starts[1:]+[n]))
    intensity, activity, edge = [],[],[]
    for a,b in windows:
        # A staccato verse can have a silent median in every grid cell.
        sounded=[volume[k] for k in range(a,b) if volume[k]>-54]
        onset_db=[max(db[j:j+5],default=-120) for j in frames[a:b] if j is not None] if db else []
        if len(sounded)<(b-a)/2 and len(onset_db)>=2:
            sounded.extend(max(-90,x-5) for x in onset_db)
        intensity.append(median(sounded) if sounded else median(volume[a:b]))
        activity.append(sum(power[a:b])*32/max(16,b-a))
        edge.append(median([colour[k] for k in range(a,b) if power[k]>=.25] or colour[a:b]))
    loud, busy, bright = map(contrast,(intensity,activity,edge))
    phrases, by_cell = [],[]
    # Use rhythmic similarity only as a cue to bring back an earlier contour.
    signatures = []
    for i,(a,b) in enumerate(windows):
        part = power[a:b]
        drive = .43*loud[i]+.44*busy[i]+.13*bright[i]
        if db and intensity[i]<-42:
            drive *= .25
        if not any(part):
            drive = 0.
        v = [x-sum(part[j%4::4])/len(part[j%4::4]) for j,x in enumerate(part)]
        norm = math.sqrt(sum(x*x for x in v))
        v = [x/norm for x in v] if norm>.35 and len(v)==32 else []
        signatures.append(v)
        motif = (sum((j+1) for j,x in enumerate(part) if x>.62)+int(bright[i]*3))%6
        phrase = dict(a=a,b=b,drive=drive,bright=bright[i],motif=motif,echo=None,
                      rise=drive-(phrases[-1]["drive"] if phrases else drive))
        phrase["db"]=intensity[i]
        phrase["voices"]=voices[a:b]
        phrases.append(phrase)
        by_cell.extend([phrase]*(b-a))
    contours=[{} for _ in phrases]
    for frame,direction in changes:
        k=round((frame/100-first)/step)
        if 0<=k<n and abs(frame/100-(first+k*step))<=min(.036,.34*step):
            a=by_cell[k]["a"]
            index=(k-phase)//32+bool(phase)
            contours[index][k-a]=direction
    link_returns(phrases,signatures,contours)
    return power,volume,colour,by_cell,phrases


def dynamics(phrases, power):
    """Require sustained contrast before assigning a passage a musical role."""
    full=[p for p in phrases if p["b"]-p["a"]==32]
    for p in phrases:
        p.update(role="steady", arrival=None)
    if len(full)<4:
        return
    # Assess pairs of eight-beat phrases. Use a rolling window so a lift
    # between two bars need not coincide with an arbitrary chart boundary.
    for i in range(len(full)-1):
        a,b=full[i:i+2]
        low,high=sorted((a["drive"],b["drive"]))
        if low>=.60 and high>=.72:
            a["role"]=b["role"]="peak"
        elif high<=.42 and low<=.32:
            a["role"]=b["role"]="light"
    # A rising four-phrase sequence needs space before the loud plateau,
    # even if its first half is not quiet compared with the whole recording.
    for i in range(2,len(full)-1):
        a,b,c,d=full[i-2:i+2]
        if (min(c["drive"],d["drive"])>=.70 and
                min(c["drive"],d["drive"])-max(a["drive"],b["drive"])>=.12 and
                c["db"]+d["db"]-a["db"]-b["db"]>=7):
            a["role"]=b["role"]="build"
    for i in range(1,len(full)):
        p=full[i]
        if p["role"]!="peak" or full[i-1]["role"]=="peak":
            continue
        before=full[max(0,i-2):i]
        if p["drive"]-sum(q["drive"] for q in before)/len(before)<.18:
            continue
        # A lift is an observed accent, not necessarily the first grid cell.
        candidates=[k for k in range(p["a"],p["a"]+12) if power[k]>=.60 and k%2==0]
        if candidates:
            p["arrival"]=max(candidates,key=lambda k:power[k]+.12*(k%4==0)-.018*(k-p["a"]))


def preview_origin(power, phrases, limit):
    """Find a 32-beat passage containing both a lead-in and a strong answer."""
    best=None
    for i,p in enumerate(phrases):
        a=p["a"]
        if a+128>limit or p["b"]-a!=32:
            continue
        group=phrases[i:i+4]
        # Reject front-loaded silence and empty rests when there is music
        # in another window. Keep a fallback for very short tracks.
        evidence=[sum(v>=.18 for v in power[q["a"]:q["b"]]) for q in group]
        if len(group)!=4 or min(evidence)<2:
            continue
        drive=[q["drive"] for q in group]
        contrast=max(drive[1:])-min(drive[:2])
        score=(.48*sum(drive)/4+.32*contrast+.20*min(1,sum(evidence)/56)
               +.13*any(q["arrival"] is not None for q in group[1:]))
        if best is None or score>best[0]:
            best=(score,a)
    if best is not None:
        return best[1]
    # Weak/fragmented recordings still get the most populated complete span.
    return max(range(0,max(1,limit-127),4),key=lambda k:sum(power[k:k+128]))


def select_hits(power, by_cell, phrases, step, slot, grade, spacing):
    # A compact phrase may have just a few strong attacks. A fast song should not
    # automatically demand more inputs per second than a slow one.
    pressure = {1:1.15,2:1.9,3:2.85,4:4.2,5:5.6,6:5.9,7:3.5}[slot]
    base = {1:1,2:4,3:7,4:11,5:13.5,6:14,7:12}[slot]
    if grade is not None:
        pressure *= max(.63,min(1.25,1+.105*(grade-base)))
    picked = set()
    for p in phrases:
        a,b,drive = p["a"],p["b"],p["drive"]
        # Stretch the middle register as well: dense masters can otherwise
        # compress every phrase into the same input load.
        drive=clamp(.5+(drive-.5)*1.43)
        budget = max(1,round((b-a)*step*pressure*(.25+1.47*drive)))
        scores = []
        for k in range(a,b):
            w = power[k]
            if w < (.09 if slot>=4 else .16):
                continue
            if k%spacing and (slot<=2 or w<.76):
                continue
            # A weak upbeat may be a pickup. Give it room if it leads a strong hit.
            accent = .19 if k%4==0 else .065 if k%2==0 else 0
            pickup = .09 if k+1<b and power[k+1]>.76 else 0
            score = w+accent+pickup
            tone=p["voices"][k-a]
            if w>=.32:
                if tone in ("low","wide") and k%4==0:
                    score+=.09
                elif tone=="high" and k%4 and slot>=4:
                    score+=.08
            # A return keeps salient shared attacks within its own budget.
            # Weak or absent echoes cannot resurrect a note in a rest.
            if p["echo"] is not None and w>=.48:
                original = phrases[p["echo"]]["a"]+k-a
                if original in picked and power[original]>=.48:
                    score += .14*min(w,power[original])
            # Re:MASTER can follow offbeat answers under the same main accents.
            # Retain the pickup and add weight to brighter intervening attacks.
            if slot==6 and k%4:
                score += .09+.14*p["bright"] if k%2 else .075
            if p.get("role")=="build" and w<.40 and k%4 and not pickup:
                continue
            if p.get("role")=="light" and w<.35 and not pickup and k%4:
                continue
            if score<(.27-.10*drive):
                continue
            scores.append((score,k))
        if not scores and slot<=3:
            scores=[(power[k],k) for k in range(a,b) if power[k]>=.48]
        # Spread tied choices over the phrase, keeping an audible entrance.
        if len(scores)<=budget:
            picked.update(k for _,k in scores)
            continue
        groups={}
        for score,k in scores:
            groups.setdefault(score,[]).append(k)
        chosen=[]
        for score in sorted(groups,reverse=True):
            tied=groups[score]
            while tied and len(chosen)<budget:
                k=min(tied) if not chosen else max(tied,key=lambda k:(
                    min(abs(k-j) for j in chosen),-k))
                chosen.append(k)
                tied.remove(k)
            if len(chosen)>=budget:
                break
        picked.update(chosen)
    return picked


def answers(power, phrases, runs, step, slot, grade, style):
    """Offer an alternating figure where the attacks have two distinct accents."""
    if slot not in (4,5,6) or (grade is not None and grade<11):
        return {}
    options=[]
    blocked={q for j,(u,s) in runs.items() for q in range(j-3,j+(s-1)*u+4)}
    hard=slot in (5,6) and (grade is None or grade>=13)
    for ph in phrases:
        if ph["drive"]<.44 or ph["role"] in ("light","build"):
            continue
        a,b=ph["a"],ph["b"]
        for stride in (1,2,4):
            if not (.084 if hard else .116)<=stride*step<=.196:
                continue
            for size in ((8,6) if hard else (6,)):
                for k in range(a,b-stride*(size-1),2):
                    end=k+stride*(size-1)
                    if any(q in blocked for q in range(k,end+1)):
                        continue
                    vals=power[k:end+1:stride]
                    if min(vals)<.21 or sum(vals)/size<.47:
                        continue
                    # An important syncopation is not a disposable in-between hit.
                    if any(power[j]>.72 for j in range(k,end) if (j-k)%stride):
                        continue
                    tones=ph["voices"][k-a:end-a+1:stride]
                    lo,hi=tones[::2],tones[1::2]
                    split=abs(lo.count("low")-hi.count("low"))+abs(lo.count("high")-hi.count("high"))
                    accent=2*abs(sum(vals[::2])-sum(vals[1::2]))/size
                    if split<2 and accent<.16:
                        continue
                    kind="weave" if (size==8 and split>=2 and ph["drive"]>=.64
                                     and sum(t in ("high","low") for t in tones)>=4
                                     and (("low" in tones and "high" in tones) or accent>=.15)
                                     and (slot==6 or grade is None or grade>=14)) else (
                        "open" if sum(vals[-2:])>sum(vals[:2]) else "parallel")
                    score=split/size+accent+.25*ph["drive"]+.10*(size==8)+.12*(ph["echo"] is not None)
                    options.append((score,k,stride,size,kind,lo.count("high")>hi.count("high")))
    out={}
    for _,k,stride,size,kind,flip in sorted(options,reverse=True):
        if all(abs(j-k)*step>=(6 if style=="rhythm" else 9) for j in out):
            runs[k]=stride,size
            out[k]=kind,flip
    return out


def supported_runs(power, phrases, step, grade, slot):
    """Find short even runs of measured attacks, not arbitrary inserts for variety."""
    runs = {}
    if slot not in (4,5,6) or (grade is not None and grade<11):
        return runs
    last = -100
    for p in phrases:
        if p["drive"]<.54 or p["b"]-p["a"]<8:
            continue
        options = []
        for stride in (1,2,4):
            gap = stride*step
            if gap<(.112 if slot==4 else .081) or gap>.202:
                continue
            for size in ((8,4) if slot>=5 and (grade is None or grade>=13) else (4,)):
                for k in range(p["a"],p["b"]-stride*(size-1),2):
                    if k-last<32:
                        continue
                    vals=power[k:k+stride*size:stride]
                    if min(vals)<.155 or sum(vals)/size<.42:
                        continue
                    if stride>1 and max(power[k+1:k+stride*(size-1):stride],default=0)>max(vals)+.18:
                        continue
                    options.append((sum(vals)/size+.033*size+.08*(k%4==0),k,stride,size))
        if options:
            _,k,stride,size=max(options)
            runs[k]=(stride,size)
            last=k+stride*size
    # An eight-key turn is the payoff, not the default response to a roll.
    # Keep a smaller opening sweep on the other eligible passages.
    ranks = []
    for k,(stride,size) in runs.items():
        if size!=8:
            continue
        phrase=next(p for p in phrases if p["a"]<=k<p["b"])
        lead=max(0.,phrase["rise"])
        score=phrase["drive"]+.6*lead+sum(power[k:k+8*stride:stride])/16
        if phrase.get("role")=="peak":
            score+=.18
        ranks.append((score,k))
    chosen=[]
    for _,k in sorted(ranks,reverse=True):
        if len(chosen)<max(1,round(len(power)*step/58)) and all(abs(k-i)*step>22 for i in chosen):
            chosen.append(k)
        else:
            runs[k]=(runs[k][0],4)
    return runs


def arrivals(power,phrases,picked,slot,step,grade,runs):
    """Reserve a real accent before assigning the preceding hand positions."""
    anchors=set()
    if slot<3:
        return anchors
    covered={j for k,(stride,size) in runs.items() for j in range(k-3,k+stride*(size-1)+4)}
    prev=-100
    for ph in phrases:
        if ph["drive"]<.30 or ph["b"]-ph["a"]<6:
            continue
        span=32 if slot==3 or ph["drive"]<.5 or (grade and grade<13) else 16
        for a in range(ph["a"],ph["b"],span):
            hits=[]
            for k in range(a,min(a+span,ph["b"])):
                if k in covered or k not in picked or k%2 or power[k]<.48:
                    continue
                if (k-prev)*step < (1.6 if slot<=4 else .85):
                    continue
                tone=ph["voices"][k-ph["a"]]
                if tone=="high" and k!=a and ph["rise"]<.18 and k%8:
                    continue
                level=power[k]+.11*(k%4==0)+.16*(k==a)+.06*(k%8==0)
                if tone in ("low","wide"):
                    level+=.10
                if level>=.81 or (ph["rise"]>.29 and level>.62):
                    hits.append((level,k))
            if hits:
                k=max(hits)[1]
                anchors.add(k)
                prev=k
    return anchors
