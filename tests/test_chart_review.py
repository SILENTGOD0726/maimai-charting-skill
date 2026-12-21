"""End-to-end regressions. Optional geometry needs a trusted MAIMURI_SOURCE."""
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from chart_review import run


def codes(d):
    return {f["code"] for f in d["flags"]}


class ReviewTest(unittest.TestCase):
    def test_export_roundtrip(self):
        text = (ROOT / "assets/phrase.draft.txt").read_text(encoding="utf-8")
        d, output = run(text, draft=True)
        plain, _ = run(output)
        self.assertEqual([dict(e, hand=None) for e in d["events"]], plain["events"])
        self.assertEqual((len(d["events"]), d["last_action"], d["terminator"]), (45, 7.125, 7.5))
        self.assertFalse(codes(d) & {"hand_overlap", "task_pressure", "cut_by_E", "short_transfer"})

    def test_defaults_and_first(self):
        d, _ = run("\ufeff&first=-0.125\n&inote_5=(160){8}1-4[8:1],,,4,,,,E")
        self.assertEqual([p["start"] for p in d["events"]], [-.125, .25, .4375])
        self.assertIn("near_tail", codes(d))

    def test_duration_variants(self):
        for spec, wait, duration in [("160#8:3", .375, .5625), ("160#2", .375, 2),
                                     ("3##1.5", 3, 1.5), ("3##8:3", 3, .75),
                                     ("0##160#8:3", 0, .5625)]:
            with self.subTest(spec=spec):
                d, _ = run(f"(120){{4}}1-4[{spec}],,,,,,,,,,E")
                slide = d["events"][1]
                self.assertEqual((slide["start"], slide["end"]), (wait, wait + duration))

    def test_variable_grid_and_prior_hold(self):
        d, _ = run("(120){4}1h[2:1],(240){8}3/7,,{#0.25}E1,,E")
        self.assertEqual([p["start"] for p in d["events"]], [0, .5, .5, .75])
        self.assertEqual(d["terminator"], 1.25)
        self.assertIn("task_pressure", codes(d))
        self.assertEqual([], d["task_free_intervals"])

    def test_early_and_exact_end(self):
        for body, reason in [("1h[2:1],E", "cut_by_E"), ("1-4[4:1],,E", "no_tail_margin"),
                             ("Ch[#1.7],,,E", "cut_by_E")]:
            self.assertIn(reason, codes(run("(120){4}" + body)[0]))

    def test_branch_and_chain(self):
        d, _ = run("(120){4}1-4[4:1]*-6[2:1],,,,E")
        self.assertEqual([p["end"] for p in d["events"]], [0, 1, 1.5])
        for note in ("1-4q7-2[1:1]", "1-4[4:1]q7[4:1]-2[2:1]"):
            d, _ = run("(120){4}" + note + ",,,,,,E")
            self.assertEqual(d["last_action"], 2.5)
            self.assertEqual(d["events"][1]["parts"], ["1-4", "4q7", "7-2"])

    def test_retrigger_after_sweep(self):
        d, _ = run("(160){16}L:6,L:7,L:8,\nR:1/L:8,,E", draft=True)
        self.assertIn("repeat_or_overlap", codes(d))
        self.assertEqual(d["transfers"][-1]["gap_s"], .09375)
        self.assertEqual(d["transfers"][-1]["chord_R"], 0)

    def test_hands_during_wait_and_after_exit(self):
        d, _ = run("(160){8}R:1-4[8:1],R:2,R:1/L:8,,R:6,,E", draft=True)
        self.assertNotIn("hand_overlap", codes(d))
        self.assertIn("short_transfer", codes(d))
        self.assertEqual(d["transfers"][-1]["pads"], ["4", "6"])
        self.assertAlmostEqual(d["transfers"][-1]["chord_R"], math.sqrt(2))
        self.assertEqual(d["transfers"][-1]["gap_s"], .1875)

    def test_hold_tail_and_conflicting_hand(self):
        d, _ = run("(120){8}R:1h[4:1],R:3,R:1,,E", draft=True)
        self.assertTrue({"hand_overlap", "zero_transfer", "repeat_or_overlap"} <= codes(d))

    def test_difficulty_and_metadata(self):
        text = "&first=1\n&inote_4=(120){4}1,E\n&inote_5=(160){8}18,,,E"
        with self.assertRaises(ValueError):
            run(text)
        d, _ = run(text, difficulty=5)
        self.assertEqual((len(d["events"]), d["terminator"]), (2, 1.5625))
        draft = "&title=L:Song\n&inote_5=(120){4}L:8,E\n&des=R:Song"
        self.assertEqual(run(draft, draft=True)[1], draft.replace("L:8", "8"))

    def test_unsupported_input_is_not_silently_dropped(self):
        for token in ("0", "1-2[4:1]", "1^5[4:1]", "1V25[4:1]", "1s3[4:1]",
                      "1-4[2:1]q7", "1-4[4:1]q7-2[4:1]", "1h[3##1]", "1\x603", "1x/"):
            with self.subTest(token=token), self.assertRaises(ValueError):
                run("(120){4}" + token + ",,,,E")
        for text in ("1,E", "(120){4}1,E,2", "(120){4}1,E1", "(120){8}R:1,2,E"):
            with self.assertRaises(ValueError):
                run(text, draft=True)

    def test_handoff_and_active_hand(self):
        draft = "(120){4}L>R:1-4[2:1],L:7,L:8,,E"
        d, plain = run(draft, draft=True)
        self.assertEqual(plain, "(120){4}1-4[2:1],7,8,,E")
        self.assertEqual([e["hand"] for e in d["events"][:2]], ["L", "R"])
        self.assertNotIn("hand_overlap", codes(d))
        self.assertIn("hand_overlap", codes(run(draft.replace("L>R:", "L:"), draft=True)[0]))
        with self.assertRaises(ValueError):
            run("(120){4}L>R:1,E", draft=True)

    def test_touch_area_normalization_and_holds(self):
        d, _ = run("(160){8}C1,C2,E1hf[4:1],3/7,,,E")
        self.assertEqual([p["pad"] for p in d["events"][:3]], ["C","C","E1"])
        self.assertTrue({"task_pressure","repeat_or_overlap"} <= codes(d))

    def test_no_silent_alternate_wait_or_stray_input(self):
        for chart in ("(120){4}1-4[4:1]*-6[0##1],,,,E",
                      "(120){4}1-4[4:1]-6[1##1],,,,,,E",
                      "1,2,3,\n&inote_5=(120){4}1,E"):
            with self.assertRaises(ValueError):
                run(chart)

    def test_clipped_phrase_and_real_gaps(self):
        src = "(120){4}L:8h[2:1]/R:1-4[4:1],,,L:7,R:2,E"
        w = run(src, draft=True, window=(.75, 2))[0]["window"]
        self.assertEqual(w["carry_in_cells"], [1,1])
        self.assertEqual(w["sustained_task_seconds"], {"L":.25,"R":.25})
        self.assertEqual(w["attack_times"], [1.5])
        self.assertEqual(w["task_free_intervals"], [[1,1.5],[1.5,2]])
        for window in ((-1, 0), (1, 4), (1, 1), (float('nan'), 1)):
            with self.assertRaises(ValueError):
                run(src, draft=True, window=window)

    def test_same_rhythm_alternative(self):
        lead = "(160){16}" + "R:1,R:2,R:3,R:4,L:5,L:6,L:7,L:8," * 2
        a = run(lead + "R:1/L:8,,,,E", draft=True)[0]
        b = run(lead[:-4] + "R:2,R:1/L:8,,,,E", draft=True)[0]
        self.assertEqual([e["start"] for e in a["events"]], [e["start"] for e in b["events"]])
        self.assertIn("repeat_or_overlap", codes(a))
        self.assertFalse(codes(b))

    def test_export_is_exclusive(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, out = Path(tmp)/"draft.txt", Path(tmp)/"maidata.txt"
            def cli(content):
                src.write_text(content, encoding="utf-8")
                return subprocess.run([sys.executable, "-B", str(ROOT/"scripts/chart_review.py"),
                                       str(src), "--draft", "--export", str(out)], capture_output=True)
            blocked = cli("(120){4}L:1h[2:1],L:5,E")
            self.assertEqual(blocked.returncode, 1)
            self.assertFalse(out.exists())
            self.assertTrue(json.loads(cli("(120){4}L:1,E").stdout)["exported"])
            self.assertEqual(cli("(120){4}L:2,E").returncode, 2)
            self.assertEqual(out.read_text(), "(120){4}1,E")


@unittest.skipUnless(os.environ.get("MAIMURI_SOURCE"), "set MAIMURI_SOURCE to a trusted source checkout")
class GeometryTest(unittest.TestCase):
    def inspect(self, body):
        return run("(160){8}" + body, geometry=Path(os.environ["MAIMURI_SOURCE"]))[0]

    def test_middle_and_far_zone(self):
        d = self.inspect("1-5[4:1],,,C/7,,,,E")
        self.assertEqual({f["pad"] for f in d["flags"] if f["code"]=="path_contact"}, {"C"})

    def test_crossing_and_separated_paths(self):
        self.assertIn("path_pair", codes(self.inspect("1-5[4:1]/3-7[4:1],,,,,E")))
        self.assertNotIn("path_pair", codes(self.inspect("1-4[4:1]/8-5[4:1],,,,,E")))

    def test_ratio_and_chain(self):
        d = self.inspect("1-3-7[2:1],,,,,,,E")
        a, b = d["events"][1]["radius_per_s"]
        self.assertAlmostEqual(a, b)
        self.assertAlmostEqual(a, (math.sqrt(2)+2)/.75, places=3)

    def test_long_hold_still_active(self):
        d = self.inspect("Ch[2:1]/1-5[4:1],,,,,E")
        self.assertIn("path_contact", codes(d))
