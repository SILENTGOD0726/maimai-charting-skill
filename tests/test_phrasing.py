"""Regression checks for motion, silence and independent review of local drafts."""
import importlib.util
import json
import math
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
import wave

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from chart_review import run
from draft_from_audio import create
from local_chart import generate, contour, section_evidence
from phrasing import listen, link_returns


def source(bpm=150):
    step=15/bpm
    duration=48
    attacks=[]
    for k in range(math.floor(duration/step)):
        if k<64 and k%4:
            continue
        w=1 if k%8==0 else .74 if k%4==0 else .35+(k*7%12)*.04
        attacks.append([k*step,w])
    return dict(slots=[5],duration=duration,bpm=bpm,anchor=0,attacks=attacks,
                energy_db=[-31]*640+[-12]*2000+[-18]*2160,
                brightness=[-15]*640+[-8]*2000+[-13]*2160)


class Phrasing(unittest.TestCase):
    def test_review_catches_old_alternating_pattern(self):
        text="(120){8}"+"1,8,"*32+",E"
        r=run(text)[0]["experience"]
        self.assertEqual(r["opposite_pct"],100)
        self.assertEqual(r["longest_cross_chain"],64)
        self.assertIn("alternation",[i["code"] for i in r["warnings"]])

    def test_long_turn_does_not_hide_an_independent_short_sweep(self):
        x=run("(120){16}1,2,3,4,,,,"+"8,7,6,5,4,3,2,1,"*4+",E")[0]["experience"]
        self.assertEqual(x["turns"],1)
        self.assertEqual(x["turn_runs"],[dict(time=.875,keys=32,groups_of_eight=4)])
        self.assertTrue({"turn","arc"}<={p["code"] for p in x["checkpoints"]})

    def test_waiting_for_a_star_is_not_a_rest(self):
        x=run("(120){4}1-4[4:1],,,,E")[0]["experience"]
        self.assertNotIn("gap",[p["code"] for p in x["checkpoints"]])

    def test_contact_groups_and_mid_slide_taps_have_distinct_cues(self):
        x=run("(120){8}1-4[4:1],,7,8,6,,B1/B2/B3,,,E")[0]["experience"]
        self.assertEqual((x["moving_taps"],x["touch_clusters"]),(1,1))
        points={i["code"]:i["time"] for i in x["checkpoints"]}
        self.assertEqual((points["moving_tap"],points["touch_cluster"]),(.75,1.5))

    def test_hand_cycle_survives_interleaved_opposite_hand(self):
        chain="".join(f"L:{pad}/R:2," for pad in "567876"*5)
        report=run("(120){8}"+chain+",E",draft=True)[0]
        cue=report["experience"]["hand_cycles"]
        self.assertEqual([(r["hand"],r["hits"]) for r in cue],[("L",30)])
        self.assertIn("hand_cycle",[w["code"] for w in report["experience"]["warnings"]])
        self.assertFalse(report["flags"])
        split="L:5,L:6,L:7,L:8,L:7,L:6,"*2
        x=run("(120){8}"+split+",,,"+split+",E",draft=True)[0]["experience"]
        self.assertEqual(x["hand_cycles"],[])

    def test_dense_taps_do_not_force_a_perpetual_pendulum(self):
        d=source(160)
        for n in (5,6):
            r=run(generate(dict(d,slots=[n],no_slides=True))["drafts"][str(n)],draft=True)[0]
            self.assertFalse(r["flags"])
            self.assertFalse(r["experience"]["hand_cycles"])
            self.assertTrue(any(m["chord_R"] and m["chord_R"]>=1.4 for m in r["transfers"]))

    def test_release_seeks_a_drop_or_a_fresh_attack(self):
        d=source(150)
        d["no_slides"]=True
        r=run(generate(d)["drafts"]["5"],draft=True)[0]
        holds=[e for e in r["events"] if e["kind"]=="hold"]
        self.assertTrue(holds)
        for e in holds:
            i=round(e["end"]*100)
            fall=sum(d["energy_db"][i-8:i])-sum(d["energy_db"][i:i+8])
            self.assertTrue(fall>=10 or any(abs(t-e["end"])<.001 and w>=.45 for t,w in d["attacks"]))

    def test_pause_is_measured_after_the_tail(self):
        ev=run("(120){4}1-5[4:1],,,,6,,,E")[0]["experience"]
        gap=next(p for p in ev["checkpoints"] if p["code"]=="gap")
        self.assertEqual((gap["time"],gap["duration"]),(1.,1.))

    def test_recap_needs_correlated_beats(self):
        weights=[1,.4,.66,0,.33,.8,0,.75]*4
        attacks=[[i*.125,v] for i,v in enumerate(weights*4)]
        p=listen(attacks,[],[],0,.125,128)[-1]
        self.assertEqual(p[3]["echo"],0)
        flat=listen([[i*.5,1] for i in range(32)],[],[],0,.125,128)[-1]
        self.assertTrue(all(x["echo"] is None for x in flat))

    def test_phrase_contrast_and_busy_hand(self):
        out=generate(source())
        r=run(out["drafts"]["5"],draft=True)[0]
        self.assertFalse(r["flags"])
        self.assertLess(r["experience"]["opposite_pct"],95)
        self.assertGreater(r["experience"]["runs"],0)
        self.assertLessEqual(r["experience"]["turns"],3)
        self.assertGreater(len([p for p in r["events"] if 9<=p["start"]<14]),
                           len([p for p in r["events"] if 0<=p["start"]<5]))

    def test_sustained_motion_allows_safe_response(self):
        d=source(238)
        d["style"]="flow"
        r=run(generate(d)["drafts"]["5"],draft=True)[0]
        slides=[e for e in r["events"] if e["kind"]=="slide"]
        self.assertTrue(slides)
        self.assertTrue(any(e["kind"]=="tap" and e["hand"]!=s["hand"] and s["start"]<=e["start"]<s["end"]
                            for e in r["events"] for s in slides))
        self.assertFalse(r["flags"])

    def test_style_changes_music_decisions_not_just_labels(self):
        d=source(180)
        result=[generate(dict(d,style=s))["reports"][0]["counts"].get("slide",0) for s in ("rhythm","flow")]
        self.assertGreater(result[1],result[0])

    def test_silence_cannot_have_a_carry_in(self):
        intervals=[[1.025,2.9],[17.35,19.73],[42,44]]
        out=generate(dict(source(),slots=list(range(1,8)),rests=intervals))
        for text in out["drafts"].values():
            r=run(text,draft=True)[0]
            for a,b in intervals:
                self.assertFalse(any(a<=e["start"]<b or e["start"]<a<e["end"] for e in r["events"]))

    def test_invalid_rest_and_style_stop(self):
        for change in (dict(rests=[[3,1]]),dict(rests=[[0,55]]),dict(style="bad"),
                       dict(rests=[[0,float("nan")]]),dict(brightness=[float("inf")])):
            with self.assertRaises(ValueError):
                generate(dict(source(),**change))

    def test_all_grades_stay_in_their_own_slot(self):
        for bpm in (85,160,238,314):
            d=source(bpm)
            out=generate(dict(d,slots=list(range(1,8))))
            for n in range(1,8):
                r=run(out["drafts"][str(n)],draft=True)[0]
                self.assertEqual(r["chart"],"inote_"+str(n))
                self.assertFalse(r["flags"],(bpm,n,r["flags"][:2]))
                if n<=3:
                    self.assertFalse(any(e["kind"]=="slide" for e in r["events"]))

    def test_single_star_motion_depends_on_cue_time_and_clearance(self):
        def route(pad=1, target=3, accent=False, other="", step=.1, echo=True):
            cells=[""]*16
            cells[0]=f"R:{pad}-{target}[16:6]"
            cells[7]=other
            power=[0.]*16
            if accent:
                power[7]=.8
            contour(cells,[(0,pad,target,6,echo)],power,[0.]*16,step)
            return cells[0][3]
        self.assertEqual(route(), "p")
        self.assertEqual(route(3,1), "q")
        self.assertEqual(route(other="L:8"), "-")
        self.assertEqual(route(other="L:B7"), "-")
        self.assertEqual(route(accent=True,other="L:7"), "v")
        self.assertEqual(route(accent=True,step=.06), "-")
        self.assertEqual(route(echo=False), "-")

    def test_advanced_flow_can_answer_with_a_short_solo(self):
        d=dict(duration=24,bpm=120,anchor=0,slots=[3],levels={"3":"8"},
               attacks=[[i*.5,.68] for i in range(48)],energy_db=[-16]*2400,style="flow")
        r=run(generate(d)["drafts"]["3"],draft=True)[0]
        self.assertFalse(r["flags"])
        self.assertIn("slide",{e["kind"] for e in r["events"]})
        self.assertNotIn("slide",generate(dict(d,no_slides=True))["reports"][0]["counts"])

    def test_basic_solo_respects_rest_and_no_slides(self):
        d=dict(duration=32,bpm=120,anchor=0,slots=[2],levels={"2":"5"},
               attacks=[[i*.5,.75] for i in range(64)],energy_db=[-18]*3200,
               style="flow",rests=[[8,11]])
        ev=run(generate(d)["drafts"]["2"],draft=True)[0]["events"]
        slides=[e for e in ev if e["kind"]=="slide"]
        self.assertTrue(slides)
        for s in slides:
            self.assertGreaterEqual(s["end"]-s["start"],.85)
            self.assertFalse(any(e["cell"]!=s["cell"] and s["start"]-.5<=e["start"]<s["end"]+.48
                                 for e in ev))
            self.assertFalse(s["start"]<11 and s["end"]>8)
        for opts in (dict(no_slides=True),dict(style="balanced"),dict(levels={"2":"4"})):
            self.assertNotIn("slide",generate(dict(d,**opts))["reports"][0]["counts"])

    def test_return_counts_use_the_exported_inputs(self):
        d=source()
        x=generate(d)["reports"][0]["experience"]
        self.assertIn("return_counts",x)
        self.assertGreaterEqual(x["return_counts"]["shared"],3)
        self.assertLessEqual(x["return_counts"]["position_only"]+x["return_counts"]["changed_action"],
                             x["return_counts"]["shared"])

    def test_one_strong_match_does_not_split_three_matching_phrases(self):
        signatures=[[1,0,0,0],[0,1,0,0],[0,0,1,0],[.85,0,0,math.sqrt(1-.85**2)],
                    [],[],[.7,0,0,math.sqrt(.51)],[0,1,0,0],[0,0,1,0]]
        parts=[dict(motif=i,echo=None) for i in range(len(signatures))]
        link_returns(parts,signatures)
        self.assertEqual([p["echo"] for p in parts[6:]],[0,1,2])
        self.assertEqual([p["match_size"] for p in parts[6:]],[3,3,3])
        self.assertEqual(parts[3]["match_size"],1)

    def test_hold_and_slide_across_a_section_boundary(self):
        events=run("(120){4}1-4[4:2]/8h[4:1],,,,3,,,E")[0]["events"]
        sec=section_evidence(events,.25,2.)
        self.assertEqual((sec["inputs"],sec["pairs"],sec["hand_seconds"],sec["free_s"]),
                         (0,0,1.25,.5))
        self.assertEqual(section_evidence(events,0,.2)["pairs"],1)
        wait=run("(120){4}1-4[4:2],,,,3,,,E")[0]["events"]
        self.assertEqual(section_evidence(wait,.1,.4)["free_s"],0)

    def test_same_phase_does_not_add_an_extra_beat(self):
        d=dict(source(),trial="start")
        r=generate(d)
        self.assertEqual(r["text"],generate(dict(d,anchor=12))["text"])
        self.assertEqual(r["trial"],dict(start=0,end=12.8,beats=32))
        self.assertLess(run(r["text"])[0]["last_action"],12.8)

    def test_preview_on_the_original_clock_with_pickup_and_rests(self):
        d=dict(source(),trial="custom",start_s=12.1,rests=[[1,2],[15,16]],end_rest=1)
        d["attacks"]=[[12.38,1] if abs(t-12.4)<1e-6 else [t,v] for t,v in d["attacks"]]
        r=generate(d)
        self.assertEqual(r["trial"],dict(start=12.4,end=25.2,beats=32))
        events=run(r["text"])[0]["events"]
        self.assertEqual(events[0]["start"],12.4)
        self.assertTrue(all(e["end"]<25.2 and (e["end"]<15 or e["start"]>=16) for e in events))

    def test_auto_preview_skips_silent_intro(self):
        d=dict(source(),trial="auto")
        d["attacks"]=[p for p in d["attacks"] if p[0]>=16]
        t=generate(d)["trial"]
        self.assertGreater(t["start"],12)
        self.assertEqual(t["beats"],32)

    def test_short_preview_clips_at_eof_or_reports_too_little_audio(self):
        d=dict(source(),trial="custom",start_s=40)
        self.assertEqual(generate(d)["trial"],dict(start=40,end=48,beats=20))
        for opts in (dict(start_s=46),dict(end_rest=5),dict(trial="unknown")):
            with self.assertRaises(ValueError):
                generate(dict(d,**opts))

    def test_extend_keeps_grid_hands_and_silence_in_all_slots(self):
        d=dict(source(),trial="auto",slots=list(range(1,8)),title="Example {16}")
        clip=generate(d)
        full=generate(dict(d,extend=True,expected=clip["text"]))
        self.assertIsNone(full["trial"])
        self.assertEqual(full["kept"],clip["trial"])
        pos=round(clip["trial"]["start"]*10)
        def cells(text):
            return [t.strip() for t in text.rsplit("{16}",1)[1].split(",")[:-1]]
        for slot,draft in full["drafts"].items():
            self.assertEqual(cells(draft)[pos:pos+128],cells(clip["drafts"][slot])[:128])
            r=run(draft,draft=True)[0]
            self.assertFalse(r["flags"])
            self.assertTrue(all(not e["start"]<pos/10<e["end"] for e in r["events"]))

    def test_extend_rejects_stale_or_missing_trial(self):
        with self.assertRaises(ValueError):
            generate(dict(source(),extend=True))
        with self.assertRaisesRegex(ValueError,"试写内容"):
            generate(dict(source(),extend=True,trial="auto",expected="edited"))

    def test_song_end_rest_does_not_silence_an_interior_trial(self):
        d=dict(source(),trial="custom",start_s=12)
        self.assertEqual(generate(d)["text"],generate(dict(d,end_rest=10))["text"])
        x=generate(dict(d,end_rest=10,extend=True))
        ev=run(x["text"])[0]["events"]
        self.assertTrue(any(22<e["start"]<24.8 for e in ev))
        self.assertTrue(all(e["end"]<38 for e in ev))

    def test_extend_clipped_trial_with_original_clock(self):
        d=dict(source(137),trial="custom",start_s=38,anchor=.07,end_rest=1)
        clip=generate(d)
        full=generate(dict(d,extend=True))
        a=clip["trial"]["start"]
        def events(g):
            return [(e["hand"],e["note"],round(e["start"]-a,4)) for e in
                    run(g["drafts"]["5"],draft=True)[0]["events"] if e["start"]>=a-1e-6]
        self.assertEqual(events(clip),events(full))
        self.assertLess(run(full["text"])[0]["last_action"],47)

    def test_short_tone_survives_the_silent_part_of_the_cell(self):
        d=dict(bpm=120,anchor=0,duration=16,slots=[4,5,6],
               attacks=[[i/4,1] for i in range(64)],energy_db=([-7]*4+[-120]*21)*64)
        bass,treble=[generate(dict(d,brightness=([v]*4+[0]*21)*64)) for v in (-28,1)]
        for slot in ("4","5","6"):
            self.assertNotEqual(bass["drafts"][slot],treble["drafts"][slot])
            for x in (bass,treble):
                ev=run(x["drafts"][slot],draft=True)[0]["events"]
                self.assertTrue({0.,4.,8.,12.}<={e["start"] for e in ev})
        self.assertEqual(bass["reports"][1]["experience"]["tone_counts"],{"low":64})
        self.assertEqual(treble["reports"][1]["experience"]["tone_counts"],{"high":64})

    def test_band_metadata_validation(self):
        for rows in (["low"],[[1,0,3]],[[1,0,0,73]],[[True,0,0,0]]):
            with self.assertRaises(ValueError):
                generate(dict(source(),band_attacks=rows))

    def test_exchange_routes_keep_their_actual_hand_sequence(self):
        d=dict(duration=32,anchor=0,bpm=160,slots=[4,5],levels={"5":"14"},
               energy_db=[-35]*800+[-9]*1600+[-32]*800,brightness=[-12]*3200)
        d["attacks"]=[[i*15/160,(.99 if i%2==0 else .6) if 80<i<256 else .24]
                      for i in range(340)]
        d["band_attacks"]=[[round(t*100),9,0,0] if w>.8 else [round(t*100),0,0,8]
                           for t,w in d["attacks"]]
        x=generate(d)
        self.assertFalse(any(f["kind"]=="weave" for f in x["reports"][0]["experience"]["figures"]))
        figures=x["reports"][1]["experience"]["figures"]
        route=next(f for f in figures if f["kind"]=="weave")
        report=run(x["drafts"]["5"],draft=True)[0]
        self.assertFalse(report["flags"])
        hits=[e["hand"]+e["pad"] for e in report["events"]
              if route["start"]-1e-5<=e["start"]<=route["end"]+1e-5]
        self.assertEqual(hits,route["hands"])
        self.assertEqual(len(hits),8)
        self.assertTrue(all(a[0]!=b[0] for a,b in zip(hits,hits[1:])))
        self.assertEqual(sum((a[0]=="L")!=(int(a[1])>4) for a in hits),1)

    def test_two_high_attacks_do_not_authorize_a_borrowed_key(self):
        from phrasing import answers
        p=dict(a=0,b=8,drive=.9,role="peak",echo=None,
               voices=["high",None,"high",None,None,None,None,None])
        x=answers([.99,.6]*4,[p],{},.1,5,14,"balanced")
        self.assertTrue(x)
        self.assertNotEqual(x[0][0],"weave")

    @unittest.skipUnless(all(importlib.util.find_spec(n) for n in ("numpy","scipy")),"optional DSP")
    def test_real_waveforms_give_different_tone_evidence(self):
        import numpy as np
        from draft_from_audio import evidence
        out=[]
        for hz in (100,3200):
            samples=np.zeros(16000*16)
            samples.reshape(64,4000)[:,:640]=.6*np.sin(2*np.pi*hz*np.arange(640)/16000)
            data=evidence(samples)
            self.assertTrue(data["band_attacks"])
            out.append(generate(dict(data,duration=16,anchor=0,bpm=120,slots=[5])))
        self.assertNotEqual(out[0]["text"],out[1]["text"])

    def test_existing_output_is_never_replaced(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest=Path(tmp)
            (dest/"maidata.txt").write_bytes(b"edited")
            with self.assertRaises(ValueError):
                create(dest/"absent.wav",dest,[5])
            self.assertEqual((dest/"maidata.txt").read_bytes(),b"edited")

    @unittest.skipUnless(shutil.which("ffmpeg") and all(importlib.util.find_spec(n) for n in ("numpy","scipy")),"optional DSP")
    def test_audio_to_reviewable_files(self):
        import numpy as np
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"test.wav"
            samples=np.zeros(16000*24,dtype="<i2")
            samples[::8000]=25000
            with wave.open(str(path),"wb") as stream:
                stream.setparams((1,2,16000,0,"NONE",""))
                stream.writeframes(samples.tobytes())
            dest=Path(tmp)/"new"
            create(path,dest,[3,4],bpm=120,anchor=0,rests=[[4,6]])
            audit=json.loads((dest/"review.json").read_text("utf8"))
            self.assertEqual(len(audit["reports"]),2)
            clip=create(path,Path(tmp)/"clip",[4],bpm=120,anchor=0,trial="custom",start_s=4.1)
            self.assertEqual(clip["trial"],dict(start=4.5,end=20.5,beats=32))
            self.assertEqual(run((Path(tmp)/"clip/maidata.txt").read_text("utf8"))[0]["first"],4.5)
            for n in (3,4):
                text=(dest/f"inote_{n}.draft.txt").read_text("utf8")
                r=run(text,draft=True)[0]
                self.assertFalse(any(4<=e["start"]<6 for e in r["events"]))
                self.assertNotIn("L:",(dest/"maidata.txt").read_text("utf8"))
