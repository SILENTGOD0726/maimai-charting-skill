"""Cross-check creative intentions, multi-slot isolation and the offline baseline."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from chart_review import run
from local_chart import generate
from studio_core import inspect_all
from intent_review import review


class Authoring(unittest.TestCase):
    def test_intent_example_and_missed_return(self):
        chart = (ROOT/"assets/gesture-ab.draft.txt").read_text("utf8")
        plan = json.loads((ROOT/"assets/intent.example.json").read_text("utf8"))
        report = run(chart,draft=True)[0]
        r = review(report,plan)
        self.assertFalse(r["unmet"])
        self.assertGreater(len(r["phrases"][-1]["comparison"]["changed_notation_offsets_s"]),0)
        plan["phrases"][-1]["gesture"]="turn"
        self.assertEqual(review(report,plan)["unmet"],["改成交互"])

    def test_carry_in_is_not_a_rest(self):
        for note in ("1h[1:1]","1-5[2:1]"):
            r = run("(120){4}"+note+",,,,,,E")[0]
            d = review(r,dict(phrases=[dict(name="停顿",start=.75,end=1.25,rest=True)]))
            self.assertEqual(d["unmet"],["停顿"])

    def test_release_launch_and_tail_are_distinct(self):
        r = run("(120){4}1-5[4:1],,,,E")[0]
        for time,action in [(0,"head"),(.5,"launch"),(1,"tail"),(.25,"release")]:
            d = review(r,dict(phrases=[dict(name="星",start=0,end=1.5,cues=[dict(time=time,action=action)])]))
            self.assertEqual(bool(d["unmet"]),action=="release")

    def test_sweep_needs_hand_evidence(self):
        for notes,expected in [("L:8,L:7,L:6,L:5",True),("L:8,R:7,L:6,R:5",False),("8,7,6,5",False)]:
            r=run("(120){16}"+notes+",,,E",draft=":" in notes)[0]
            p=dict(phrases=[dict(name="扫",start=0,end=.5,gesture="sweep")])
            self.assertEqual(not review(r,p)["unmet"],expected)

    def test_avoid_and_slot_validation(self):
        r=run("&inote_4=(120){4}1/2,,,E")[0]
        p=dict(slot="inote_4",phrases=[dict(name="去掉双押",start=0,end=.5,avoid=["pair"])])
        self.assertTrue(review(r,p)["unmet"])
        p["slot"]="inote_5"
        with self.assertRaises(ValueError):
            review(r,p)

    def test_batch_does_not_hide_broken_white_or_empty_slots(self):
        t="&inote_2=\n&inote_3=(120){4}3,E\n&inote_5=(120){4}4,E\n&inote_6=(120){4}1/1,,E"
        r=inspect_all(dict(text=t))
        self.assertTrue(r["blocked"])
        self.assertEqual([x["slot"] for x in r["rows"]],["inote_3","inote_5","inote_6"])
        self.assertEqual([x["blocked"] for x in r["rows"]],[False,False,True])
        self.assertTrue(inspect_all(dict(text=t[:-1]))["rows"][-1]["error"])

    def data(self):
        return dict(slots=list(range(1,8)),duration=24,bpm=120,anchor=0,
                    levels={"4":"11+"},attacks=[[i/8,1] for i in range(192)])

    def test_seven_slots_reparse_and_no_metadata_injection(self):
        data=self.data()
        data["title"]="Test\n&first=123\n&inote_1="
        out=generate(data)
        t=out["text"]
        self.assertNotIn("L:",t)
        self.assertEqual(t.count("&first="),1)
        self.assertIn("&lv_4=11+",t)
        result=inspect_all(dict(text=t))
        self.assertEqual(len(result["rows"]),7)
        self.assertFalse(result["blocked"])
        for k,draft in out["drafts"].items():
            a=run(draft,draft=True)[0]
            b=run(t,difficulty=int(k))[0]
            self.assertEqual([dict(e,hand=None) for e in a["events"]],b["events"])
            self.assertLessEqual(b["last_action"],24)

    def test_impulses_do_not_imply_a_long_note(self):
        data=self.data()
        data["attacks"]=data["attacks"][::4]
        data["energy_db"]=[-100]*2400
        self.assertFalse(any(e["counts"].get("hold") or e["counts"].get("slide") for e in generate(data)["reports"]))
        data["energy_db"]=[-14]*2400
        self.assertTrue(any(e["counts"].get("hold") for e in generate(data)["reports"]))

    def test_reject_empty_or_unknown_choices_and_silence(self):
        for change in (dict(slots=[]),dict(slots=[4,4]),dict(slots=[0]),dict(attacks=[]),
                       dict(bpm=float("nan")),dict(attacks=[[0,0]]*10)):
            with self.assertRaises(ValueError):
                generate({**self.data(),**change})

    def test_silence_in_audio_not_filled_by_grid(self):
        data=self.data()
        data["attacks"]=[a for a in data["attacks"] if not 8<=a[0]<15]
        for draft in generate(data)["drafts"].values():
            self.assertFalse(any(8<=e["start"]<15 for e in run(draft,draft=True)[0]["events"]))

    def test_empty_return_and_free_text_do_not_report_success(self):
        r=run("(120){4}1,2,3,4,,,,,E")[0]
        plan=dict(phrases=[dict(name="first",start=0,end=2,idea="唱得更舒展"),
                           dict(name="return",start=2,end=4,return_of="first")])
        d=review(r,plan)
        self.assertEqual(d["unmet"],["return"])
        self.assertEqual([m["name"] for m in d["manual_review"]],["first","return"])

    def test_relay_is_two_sweeps_and_a_turn(self):
        chart=(ROOT/"assets/gesture-ab.draft.txt").read_text("utf8")
        report=run(chart,draft=True)[0]
        for gesture in ("sweep","turn","relay"):
            d=review(report,dict(phrases=[dict(name="arc",start=2,end=3,gesture=gesture)]))
            self.assertFalse(d["unmet"])
            self.assertEqual(len(d["phrases"][0]["arcs"][0]["sweeps"]),2)

    def test_grade_no_slides_and_rest_affect_notes(self):
        data=dict(slots=[5],duration=32,bpm=120,anchor=0,attacks=[[i/2,1] for i in range(64)],
                  no_slides=True,end_rest=2,energy_db=[-12]*3200)
        versions=[]
        for lv in ("12","14+"):
            r=run(generate(dict(data,levels={"5":lv}))["text"])[0]
            self.assertTrue(r["last_action"]<30 and r["terminator"]>=32)
            self.assertFalse(any(e["kind"]=="slide" for e in r["events"]))
            versions.append(r["events"])
        self.assertNotEqual(*versions)

    def test_even_pulse_is_not_endless_pairs(self):
        d=generate(dict(duration=32,bpm=120,anchor=0,attacks=[[i*.5,1] for i in range(64)],
                        slots=[5],levels={"5":"14+"},no_slides=True,end_rest=4))
        notes=run(d["text"])[0]["events"]
        instants={e["start"] for e in notes}
        self.assertLess(len(notes)-len(instants),len(instants)/2)

    def test_break_tail_is_not_a_break_head(self):
        r=run("(120){4}1-4[4:1]b,,,,E")[0]
        d=review(r,dict(phrases=[dict(name="尾",start=0,end=1.5,
            cues=[dict(time=0,action="break"),dict(time=1,action="break_tail")])]))
        self.assertEqual([x["met"] for x in d["phrases"][0]["cues"]],[False,True])
