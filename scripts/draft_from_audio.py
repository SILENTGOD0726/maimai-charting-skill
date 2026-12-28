"""Create a local editing baseline in a new directory, without contacting an AI service."""
import argparse
import json
from pathlib import Path
import sys

from audio_plan import analyze, MAX_SECONDS
from local_chart import generate
from pitch_evidence import measure_pitch


def evidence(samples):
    """Use the same 10 ms envelope and high-frequency cue as the browser."""
    import numpy as np
    from audio_review import RATE
    hop=RATE//100
    block=np.pad(samples,(0,(-len(samples))%hop)).reshape(-1,hop).astype(float)
    power=(block**2).sum(axis=1)
    # Match the offline browser's two smoothers at 16 kHz. These are broad
    # energy cues, not stems, instrument labels or pitch estimates.
    from scipy.signal import lfilter
    x=block.ravel()
    bass=lfilter([.08],[1,-.92],x)
    body=lfilter([.6],[1,-.4],x)
    def db(y):
        return np.rint(10*np.log10(np.maximum(1e-12,(y.reshape(-1,hop)**2).mean(axis=1)))).clip(-120,30).astype(int)
    bands=np.stack((db(bass),db(body-bass),db(x-body)),axis=1)
    def band_cue(i):
        pre=bands[max(0,i-4):i]
        post=bands[i:i+3]
        return [int(i),*(post.max(axis=0)-np.maximum(-72,pre.max(axis=0) if len(pre) else -72)).clip(-60,72).tolist()]
    slope=(np.diff(block.ravel(),prepend=0).reshape(-1,hop)**2).sum(axis=1)
    flux=np.maximum(0,np.diff(np.log1p(100*power),prepend=0))
    flux+=np.maximum(0,np.diff(np.log1p(300*slope),prepend=0))
    peaks=[]
    for i,v in enumerate(flux):
        if v<.035 or (i and v<flux[i-1]) or (i+1<len(flux) and v<=flux[i+1]):
            continue
        if peaks and i-peaks[-1]<5:
            if v<=flux[peaks[-1]]:
                continue
            peaks.pop()
        peaks.append(i)
    scale=sorted(flux[peaks])[int(.93*len(peaks))] if peaks else 1.
    return dict(pitch_frames=measure_pitch(samples, RATE),
                band_attacks=[band_cue(i) for i in peaks],
                energy_db=np.rint(10*np.log10(np.maximum(1e-12,power/hop))).clip(-120,30).astype(int).tolist(),
                brightness=np.rint(10*np.log10((slope+1e-9)/(power+1e-9))).clip(-60,6).astype(int).tolist(),
                attacks=[[i/100,min(1.,float(flux[i]/scale))] for i in peaks if i/100<len(samples)/RATE])


def create(path, output, slots, level=None, style="balanced", bpm=None, anchor=None,
           rests=None, no_slides=False, end_rest=0, trial="full", start_s=None, extend=False):
    if output.exists():
        raise ValueError("Output already exists. Choose a new directory to preserve existing edits.")
    if level and len(slots)!=1:
        raise ValueError("--level is for a single difficulty")
    from audio_review import decode_local, RATE
    samples=decode_local(path,0,MAX_SECONDS+1)
    plan=analyze(samples,bpm,anchor)
    if not plan["grid"]:
        raise ValueError("No reliable beat grid. Verify the source before drafting.")
    grid=plan["grid"]
    result=generate(dict(title=path.stem,slots=slots,levels={str(slots[0]):level} if level else {},
                         duration=len(samples)/RATE,bpm=grid["bpm"],anchor=grid["anchor_s"],
                         style=style,rests=rests or [],no_slides=no_slides,end_rest=end_rest,
                         trial=trial,start_s=start_s,extend=extend,**evidence(samples)))
    for row in result["reports"]:
        row["experience"].pop("timeline",None)
    audit=dict(status="editing_baseline",grid=grid,warnings=plan["warnings"],
               listening_pairs=plan["listening_pairs"],style=style,rests=rests or [],
               no_slides=no_slides,end_rest=end_rest,trial=result["trial"],kept=result["kept"],reports=result["reports"])
    output.mkdir(parents=True,exist_ok=False)
    (output/"maidata.txt").write_bytes(result["text"].encode("utf8"))
    for slot,draft in result["drafts"].items():
        (output/f"inote_{slot}.draft.txt").write_bytes(draft.encode("utf8"))
    (output/"review.json").write_bytes(json.dumps(audit,ensure_ascii=False,indent=2).encode("utf8"))
    return audit


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("audio",type=Path)
    ap.add_argument("output",type=Path)
    ap.add_argument("--difficulty",type=int,nargs="+",choices=range(1,8),required=True)
    ap.add_argument("--level")
    ap.add_argument("--style",choices=("balanced","flow","rhythm"),default="balanced")
    ap.add_argument("--bpm",type=float)
    ap.add_argument("--anchor",type=float)
    ap.add_argument("--rest",type=float,nargs=2,action="append")
    ap.add_argument("--end-rest",type=float,default=0)
    ap.add_argument("--no-slides",action="store_true")
    ap.add_argument("--trial",choices=("full","auto","start","custom"),default="full")
    ap.add_argument("--start-s",type=float,help="Absolute audio second for --trial custom")
    ap.add_argument("--extend",action="store_true",help="Keep this trial inside a full-song draft")
    args=ap.parse_args()
    if args.extend and args.trial=="full":
        ap.error("--extend requires a trial range")
    if (args.trial=="custom")!=(args.start_s is not None):
        ap.error("Use --trial custom and --start-s together.")
    try:
        audit=create(args.audio,args.output,args.difficulty,args.level,args.style,args.bpm,args.anchor,
                     args.rest,args.no_slides,args.end_rest,args.trial,args.start_s,args.extend)
        print(json.dumps(audit,ensure_ascii=False,allow_nan=False))
    except (ValueError,ImportError,OSError) as exc:
        print("Draft incomplete: "+str(exc),file=sys.stderr)
        return 1
    return 0


if __name__=="__main__":
    sys.exit(main())
