"""Regression checks for music landmarks and reprise comparisons."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from chart_review import run


class MusicReviewTest(unittest.TestCase):
    def test_return_keeps_only_the_transposed_notes_separate(self):
        d=run("(120){4}1-3[4:1],,,5,2-4[4:1],,7,6b,,,E",
              window=(0,2),compare=(2,4))[0]["comparison"]
        self.assertEqual(d["position_only_offsets_s"],[0])
        self.assertEqual(d["changed_action_offsets_s"],[1.5])
        self.assertEqual(d["second_only_offsets_s"],[1])
        for token in ("2p4[4:1]","2-5[4:1]","2-4[4:2]","2-4[4:1]b"):
            d=run("(120){4}1-3[4:1],,,,"+token+",,,,,E",
                  window=(0,2),compare=(2,4))[0]["comparison"]
            self.assertEqual(d["changed_action_offsets_s"],[0],token)

    def test_export_keeps_trailing_fields_separate(self):
        for ending in ("E,\n","E,  \n\n","E\n","E,\r\n"):
            src="&title=test\n&inote_5=(120){4}L:5,,, "+ending+"&des=Tester\n"
            draft,plain=run(src,draft=True)
            self.assertEqual(plain,src.replace("L:",""))
            replay=run(plain)[0]
            self.assertEqual(replay["terminator"],draft["terminator"])
            self.assertEqual(replay["events"],[dict(e,hand=None) for e in draft["events"]])

    def test_reprise_and_deliberate_pause(self):
        draft = (ROOT / "assets/reprise.draft.txt").read_text(encoding="utf-8")
        report, plain = run(draft, draft=True, window=(0, 8), compare=(8, 16),
                            cues=[.75, 2.5, 3.5, 13, 15, 15.5])
        self.assertEqual(report["flags"], [])
        self.assertEqual(report["terminator"], 16)
        self.assertEqual(report["window"]["attack_instants"], 20)
        self.assertEqual(report["second_window"]["attack_instants"], 22)
        self.assertEqual(report["second_window"]["longest_free_s"], .625)
        self.assertEqual(len(report["comparison"]["shared_offsets_s"]), 16)
        self.assertEqual([[x["action"] for x in cue["coincident"]] for cue in report["cues"]],
                         [["release", "tap"], ["launch"], ["tail"], ["tail","tail"], [], ["tap","tap"]])
        self.assertEqual(report["cues"][4]["continuing"], [])
        self.assertEqual(run(plain, window=(0,8), compare=(8,16))[0]["comparison"],
                         report["comparison"])

    def test_earlier_slide_and_hold_in_a_quiet_window(self):
        d, _ = run("&first=1\n&inote_5=(120){4}1-4[2:1]/8h[2:1],,,,E",
                   window=(1.6,2.25), cues=[1.8,2,2.5])
        self.assertEqual(d["window"]["attack_instants"], 0)
        self.assertEqual(d["window"]["longest_free_s"], 0)
        self.assertEqual(d["window"]["carry_out_cells"], [1])
        self.assertCountEqual([e["kind"] for e in d["cues"][0]["continuing"]], ["slide","hold"])
        self.assertEqual(d["cues"][1]["coincident"][0]["action"], "release")
        self.assertEqual(d["cues"][2]["coincident"][0]["action"], "tail")

    def test_same_rhythm_with_different_hands_and_notation(self):
        d, _ = run("(120){4}1/8,2,3,4,8/1,2b,3,4,E", window=(0,2), compare=(2,4))
        self.assertEqual(d["window"]["simultaneous_instants"], 1)
        self.assertEqual(d["window"]["new_inputs"], 5)
        self.assertEqual(d["comparison"]["shared_offsets_s"], [0,.5,1,1.5])
        self.assertEqual(d["comparison"]["changed_notation_offsets_s"], [.5])

    def test_cues_use_chart_time_and_millisecond_rounding(self):
        d, _ = run("&first=-0.5\n&inote_5=(180){4}1,2,3,E", cues=[-.167, .1667, .169])
        self.assertEqual([len(c["coincident"]) for c in d["cues"]], [1,1,0])

    def test_bad_windows_and_cues(self):
        for values in [dict(compare=(0,1)), dict(window=(0,1),compare=(1,1.5)),
                       dict(window=(0,1),compare=(1,3)), dict(cues=[2.1]),
                       dict(cues=[float("nan")]), dict(cues=[-.1])]:
            with self.subTest(values=values), self.assertRaises(ValueError):
                run("(120){4}1,2,3,4,E", **values)

    def test_community_break_form_is_read_only(self):
        text = "(120){4}1-4b[4:1],,,E"
        d, original = run(text)
        self.assertEqual(original, text)
        self.assertEqual(d["alternate_break_cells"], [1])
        self.assertEqual(d["events"][1]["end"], 1)
        self.assertEqual(d["events"][1]["note"], "1-4b[4:1]")
        with self.assertRaises(ValueError):
            run(text.replace("1-4", "R:1-4"), draft=True)
        for token in ["1-4b[4:1]b", "1-4b[4:1]-6[8:1]", "1-4bb[4:1]"]:
            with self.subTest(token=token), self.assertRaises(ValueError):
                run("(120){4}" + token + ",,,,E")
