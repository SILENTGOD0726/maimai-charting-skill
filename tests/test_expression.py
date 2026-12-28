import importlib.util
import math
import sys
import unittest
from unittest.mock import patch
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))

from chart_review import run
from local_chart import generate
from phrasing import link_returns, melodic_changes


def metronome_input():
    return dict(bpm=120, anchor=0, duration=16, no_slides=True,
                slots=[5], levels={"5":"14"}, energy_db=[-19]*1600,
                attacks=[[i*.5,.83] for i in range(32)])


def events(out):
    return run(out["drafts"]["5"],draft=True)[0]["events"]


def accent_fixture(bpm, peaks, sweeps=None):
    step=15/bpm
    background={k:.56 for k in range(32,140,4)}
    data=metronome_input()
    data.update(bpm=bpm,attacks=[[k*step,w] for k,w in sorted((background | peaks).items())])
    # Isolate assignment and booking from the phrase candidate selector.
    with patch.multiple("local_chart", supported_runs=lambda *args: sweeps or {},
                        answers=lambda *args: {}, arrivals=lambda *args: set()):
        return {e["cell"]-1 for e in events(generate(data))}


class ExpressionTests(unittest.TestCase):
    def test_offbeat_melodic_changes_can_replace_fill_without_losing_downbeats(self):
        data=metronome_input()
        # Steady backing, clear pitches moving at two offbeat locations.
        frames=[[i,n] for a,b,n in [(0,26,60),(26,76,64),(76,126,67)] for i in range(a,b,2)]
        before={e["start"] for e in events(generate(data))}
        after=generate(dict(data,pitch_frames=frames))
        times={e["start"] for e in events(after)}
        self.assertEqual({.25,.75}-before,{.25,.75})
        self.assertEqual(times-before,{.25,.75})
        self.assertTrue(before.issubset(times))
        self.assertEqual(after["reports"][0]["flags"],0)
        limited=generate(dict(data,pitch_frames=frames,rests=[[.68,.82]]))
        self.assertNotIn(.75,{e["start"] for e in events(limited)})

    def test_pitch_ambiguity_and_short_peaks_do_not_create_a_line(self):
        constant=[[i,64] for i in range(0,100,2)]
        jumps=[[i,n] for a,b,n in [(0,20,60),(20,40,72),(40,60,60)] for i in range(a,b,2)]
        flutter=[[i,60+i%7] for i in range(0,60,2)]
        for rows in (constant,jumps,flutter):
            self.assertEqual(melodic_changes(rows),[])
        with self.assertRaisesRegex(ValueError,"持续音高"):
            generate(dict(metronome_input(),pitch_frames=[[2,64],[2,67]]))

    def test_opposing_pitch_contours_do_not_link_just_from_shared_rhythm(self):
        rhythm=[.5,-.5,.5,-.5]
        phrase=lambda i:dict(echo=None,motif=i)
        contours=[{i:1 for i in range(4)}, {}, {}, {i:-1 for i in range(4)}]
        phrases=[phrase(i) for i in range(4)]
        link_returns(phrases,[rhythm,[],[],rhythm],contours)
        self.assertIsNone(phrases[3]["echo"])
        link_returns(phrases,[rhythm,[],[],rhythm])
        self.assertEqual(phrases[3]["echo"],0)

    def test_breath_drops_weak_transient_and_preserves_return(self):
        data=metronome_input()
        data["energy_db"][566:627]=[-56]*61
        # The strong return at six seconds takes precedence over the RMS.
        data["attacks"].append([5.75,.32])
        before=generate(dict(data,energy_db=[-19]*1600))
        after=generate(data)
        breath=after["reports"][0]["experience"]["phrase_breath"]
        self.assertEqual(breath,dict(start=5.66,end=6.0))
        self.assertIn(5.75,{e["start"] for e in events(before)})
        self.assertFalse(any(e["start"]<6 and e["end"]>=5.66 for e in events(after)))
        self.assertIn(6.0,{e["start"] for e in events(after)})

    def test_chord_leaves_a_hand_for_syncopated_accent(self):
        actual=accent_fixture(240,{16:.91,18:1.,20:.95,24:.95})
        self.assertTrue({16,18,20,24}.issubset(actual))

    def test_hold_avoids_booking_both_hands_at_its_release(self):
        actual=accent_fixture(200,{4:.57,8:.62,12:.83,14:.93,16:1.,18:1.,20:1.,22:.57})
        self.assertTrue({14,16,18,20}.issubset(actual))

    def test_short_sweep_keeps_offbeat_reply_or_gives_way(self):
        one=accent_fixture(200,{10:.65,14:.90,16:.98,18:.96,19:.97,20:.99,22:.97,24:.90},
                           {16:(2,4)})
        self.assertTrue({16,18,19,20,22}.issubset(one))
        two=accent_fixture(200,{10:.65,14:.90,16:.98,18:.96,19:.97,20:.99,21:.98,22:.97,24:.90},
                           {16:(2,4)})
        self.assertTrue({19,21}.issubset(two))

    def test_opted_in_reach_lesson_reports_changed_grid_and_keeps_the_trial(self):
        step=15/140
        data=dict(duration=36,anchor=0,bpm=140,slots=[5],levels={"5":"14"},
                  no_slides=True,energy_db=[-19]*3600,
                  attacks=[[k*step,.91 if k%4==0 else .61] for k in range(0,336,3)])
        baseline=generate(data)
        self.assertNotIn("reach_review",baseline["reports"][0]["experience"])
        updated=generate(dict(data,easy_reach=True))
        self.assertNotEqual(baseline["drafts"],updated["drafts"])
        diff=updated["reports"][0]["experience"]["reach_review"]
        self.assertGreater(diff["count"],0)
        self.assertEqual(diff["times"],sorted(diff["times"]))
        self.assertEqual(updated["baselines"]["5"],baseline["drafts"]["5"])
        self.assertEqual(diff["samples"][0],diff["times"][0])
        self.assertLessEqual(len(diff["samples"]),3)
        self.assertTrue(all(b-a>=6 for a,b in zip(diff["samples"],diff["samples"][1:])))
        trial=dict(data,easy_reach=True,trial="auto")
        preview=generate(trial)
        full=generate(dict(trial,extend=True,expected=preview["text"]))
        self.assertEqual(full["kept"],preview["trial"])
        start,end=(preview["trial"][key] for key in ("start","end"))
        def segment(out):
            # &first is written to six decimal places for both export headers.
            return [(e["note"],e["hand"],(e["start"],e["end"])) for e in events(out)
                    if start-1e-6<=e["start"]<end-1e-6]
        clip,extended=segment(preview),segment(full)
        self.assertEqual(len(clip),len(extended))
        for a,b in zip(clip,extended):
            self.assertEqual(a[:2],b[:2])
            for x,y in zip(a[2],b[2]):
                self.assertAlmostEqual(x,y,delta=1e-6)
        with self.assertRaisesRegex(ValueError,"复盘应用"):
            generate(dict(data,easy_reach="yes"))

    def test_rehearsal_uses_same_hand_and_real_release_time(self):
        turn=run("(120){16}L:5,,L:7,,L:5,,,,E",draft=True)[0]["experience"]["rehearsal"]
        self.assertEqual((turn[0]["pads"],turn[0]["gap_ms"]),(["5","7","5"],250))
        other=run("(120){16}L:5,,R:7,,L:5,,,,E",draft=True)[0]["experience"]["rehearsal"]
        self.assertEqual(other,[])
        hold=run("(120){16}L:5h[4:1],,,,,,L:7,,,,E",draft=True)[0]["experience"]["rehearsal"]
        self.assertEqual((hold[0]["code"],hold[0]["start"],hold[0]["time"]),
                         ("release_reach",.5,.75))

    @unittest.skipUnless(importlib.util.find_spec("numpy"),"optional NumPy FFT")
    def test_fft_tracks_legato_notes_but_omits_equal_strength_chord(self):
        import numpy as np
        from pitch_evidence import measure_pitch

        rate=16000
        t=np.arange(rate*2)/rate
        frequency=np.repeat([262.,330.,392.,330.],rate//2)
        signal=.14*np.sin(2*np.pi*np.cumsum(frequency)/rate)
        changes=melodic_changes(measure_pitch(signal,rate))
        self.assertEqual([d for _,d in changes],[1,1,-1])
        self.assertTrue(all(abs(at-target)<=3 for (at,_),target in zip(changes,[50,100,150])))
        ambiguous=.14*(np.sin(2*math.pi*262*t)+np.sin(2*math.pi*392*t))
        frames=measure_pitch(ambiguous,rate)
        self.assertLessEqual(len(frames),2)
