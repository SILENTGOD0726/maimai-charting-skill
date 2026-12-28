"""User-facing regressions. Local requests only, no recordings or server left behind."""
from pathlib import Path
import http.client
import importlib.util
import json
import subprocess
import sys
import tempfile
import threading
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
from chart_review import blocks_export, run
from project_lessons import match_lessons
from studio import StudioServer, inspect_score


class UserExperience(unittest.TestCase):
    def test_offline_crossings_and_centre_without_external_libraries(self):
        cases=[("1-5[4:1]/3-7[4:1],,,,,E","path_pair"),
               ("1-5[4:1],,,C,,,,E","path_contact"),
               ("Ch[2:1]/1-5[4:1],,,,,E","path_contact")]
        for body,code in cases:
            r=inspect_score(dict(text="(160){8}"+body))
            f=next(f for f in r["flags"] if f["code"]==code)
            self.assertEqual(r["geometry"],"straight_only")
            self.assertAlmostEqual(f["time"],.5625)
            self.assertEqual(f["level"],"risk")
            self.assertFalse(r["blocked"])

    def test_offline_straight_check_avoids_unrelated_contacts(self):
        for text in ["1-4[4:1]/8-5[4:1],,,,,E","1-5[4:1],,,7,,,,E",
                     "1-5[4:1],,,6,,C,,,E","1-5[4:1],,3-7[4:1],,,,,E"]:
            r=inspect_score(dict(text="(160){8}"+text))
            self.assertFalse(any(f["code"].startswith("path_") for f in r["flags"]))

    def test_shared_tail_is_not_a_crossing(self):
        r=inspect_score(dict(text="(120){16}1-5[4:1]/3-5[4:1],,,,,,,,,,E"))
        self.assertEqual([(f["code"],f["time"]) for f in r["flags"]],[("near_tail",1.)])

    def test_centre_boundary_is_symmetric_in_all_directions(self):
        for pad in range(1,9):
            for wait in (".535",".465"):
                s=f"(120){{16}}{pad}-{(pad+3)%8+1}[0{wait}##0.5],,,,,,C,,,,E"
                self.assertIn("path_contact",[f["code"] for f in inspect_score(dict(text=s))["flags"]])

    def test_straight_risk_can_reuse_a_matching_lesson(self):
        lesson=dict(id="cue",trigger="path_contact",status="retested",
                    check="核对中心",evidence="交点回看")
        r=inspect_score(dict(text="(160){8}1-5[4:1],,,C,,,,E",lessons=[lesson]))
        self.assertEqual(len(r["lessons"]["matches"]),1)
        self.assertFalse(r["lessons"]["unavailable"])

    def test_exported_lessons_fit_the_reimport_limit(self):
        from studio_core import validate_records
        rows=[dict(id="item-"+str(i),trigger="short_transfer",status="retested",
                   check="测"*500,evidence="据"*500) for i in range(82)]
        self.assertGreater(len(json.dumps(rows,ensure_ascii=False,indent=2).encode()),256000)
        with self.assertRaisesRegex(ValueError,"256000"):
            validate_records(rows)
        self.assertEqual(validate_records(rows[:80]),rows[:80])

    def test_zero_time_flight_blocks_both_interfaces(self):
        src = "(120){4}L:1h[4:1],L:5,,E"
        r = inspect_score(dict(text=src, draft=True))
        self.assertTrue(r["blocked"])
        self.assertNotIn("plain", r)
        self.assertEqual([(f["code"], f["level"]) for f in r["flags"]],
                         [("impossible_transfer", "block")])
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"in.txt"
            out = Path(d)/"out.txt"
            p.write_text(src, encoding="utf8")
            proc = subprocess.run([sys.executable, "-B", str(ROOT/"scripts/chart_review.py"),
                                   str(p), "--draft", "--export", str(out)], capture_output=True)
            self.assertEqual(proc.returncode, 1)
            self.assertFalse(out.exists())
            self.assertFalse(json.loads(proc.stdout)["exported"])

    def test_same_pad_or_other_hand_is_not_a_flight(self):
        for second in ("L:1", "R:5"):
            report, _ = run("(120){4}L:1h[4:1],"+second+",,E", draft=True)
            self.assertFalse(blocks_export(report))
            self.assertNotIn("impossible_transfer", [i["code"] for i in report["flags"]])

    def test_duplicate_tap_vs_valid_restrike_or_launch(self):
        for s in ("(120){4}1/1,,E", "(120){4}R:2/L:2,,E", "(120){4}11,,E"):
            d = inspect_score(dict(text=s, draft="R:" in s))
            self.assertTrue(d["blocked"])
            self.assertIn("duplicate_tap", [f["code"] for f in d["flags"]])
        for s in ("(120){4}1-4[4:1],1,,,E", "(120){4}1h[4:1],1,,E"):
            self.assertFalse(inspect_score(dict(text=s))["blocked"])

    def test_zero_time_centre_to_rim_and_reverse(self):
        for s in ("R:Ch[4:1],R:8", "R:1h[4:1],R:C"):
            r = inspect_score(dict(text="(120){4}"+s+",,E", draft=True))
            self.assertTrue(r["blocked"])
            self.assertEqual(r["transfers"][0]["chord_R"], 1.)
            self.assertEqual(r["flags"][0]["code"], "impossible_transfer")
        self.assertFalse(inspect_score(dict(text="(120){4}R:Ch[4:1],L:8,,E", draft=True))["blocked"])

    def test_slide_exit_not_head(self):
        a = inspect_score(dict(text="(120){4}R:1-5[4:1],,R:1,,E", draft=True))
        b = inspect_score(dict(text="(120){4}R:1-5[4:1],,R:5,,E", draft=True))
        self.assertTrue(a["blocked"])
        self.assertFalse(b["blocked"])

    def test_score_source_and_selected_difficulty(self):
        text = "&title=示例\n&inote_4=(120){4}1,E\n&inote_5=\n(120){16}8,8,,E"
        data = inspect_score(dict(text=text))
        self.assertEqual(data["selected"], "inote_5")
        self.assertEqual(data["flags"][0]["level"], "info")
        self.assertEqual(data["flags"][0]["source"][0]["line"], 4)
        self.assertEqual(inspect_score(dict(text=text, slot="inote_4"))["flags"], [])

    def test_bad_notation_preserves_line_and_difficulty_choices(self):
        data = inspect_score(dict(text="&inote_4=(120){4}1,E\n&inote_5=\n(120){8}2,\n9,E"))
        self.assertIn("unsupported note", data["error"])
        self.assertEqual(data["line"], 4)
        self.assertEqual(data["slots"], ["inote_4", "inote_5"])

    def test_read_only_pseudo_each_separates_inputs_without_grid_drift(self):
        token = chr(96)
        raw = "(120){4}1"+token+"2"+token+"3/4,5,,E"
        d = inspect_score(dict(text=raw))
        self.assertEqual([a["start"] for a in d["events"]], [0,.001,.002,.002,.5])
        self.assertEqual(d["pseudo_each_cells"], [1])
        self.assertNotIn("plain", d)
        self.assertIn("error", inspect_score(dict(text=raw.replace(token,token*2))))
        with self.assertRaises(ValueError):
            run(raw, pseudo_each=True, draft=True)

    def test_read_only_short_hold_and_comment_preserve_timing(self):
        text = "(120){4}7h,\n|| note speed: 7, touch: 8\nCh,1h[4:1]b,,E"
        d, original = run(text)
        self.assertEqual(original, text)
        self.assertEqual(d["comment_lines"], [2])
        self.assertEqual(d["instant_hold_cells"], [1, 2])
        self.assertEqual(d["alternate_break_cells"], [3])
        self.assertAlmostEqual(d["events"][0]["end"], 2 / 1280)
        self.assertEqual(d["source_cells"][2]["line"], 3)
        self.assertEqual(d["events"][2]["end"], 1.5)
        for bad in ("1h[4:0]", "1bh[4:1]b", "1hh", "1||2"):
            with self.assertRaises(ValueError):
                run("(120){4}"+bad+",,,E")

    def test_append_e_is_opt_in_and_does_not_hide_a_cut(self):
        src = "&title=例🎧\n&inote_5=(120){4}1h[1:1],\n&des=test"
        data = inspect_score(dict(text=src))
        self.assertIn("missing standalone E", data["error"])
        pos = data["append_at"]
        self.assertEqual(src[pos:], "\n&des=test")
        fixed = inspect_score(dict(text=src[:pos]+"\nE"+src[pos:]))
        self.assertTrue(fixed["blocked"])

    def test_lesson_window_preserves_lead_in_and_excludes_end(self):
        src = (ROOT/"assets/gesture-ab.draft.txt").read_text("utf8")
        example = ROOT/"assets/lessons.example.json"
        report = run(src, draft=True, window=(3.5,9.5))[0]
        r = match_lessons(report, example)
        self.assertEqual([x["time"] for x in r["matches"][0]["occurrences"]], [3.5])
        self.assertEqual(r["outside_window"][0]["count"], 1)
        both = run(src, draft=True, window=(0,6), compare=(6,12))[0]
        self.assertEqual(len(match_lessons(both, example)["matches"][0]["occurrences"]), 2)

    @unittest.skipUnless(all(importlib.util.find_spec(m) for m in ("numpy","scipy")), "optional DSP")
    def test_short_tempo_change_is_not_claimed_stable(self):
        import numpy as np
        from audio_plan import analyze
        from audio_review import RATE
        samples = []
        for bpm in (120,240,120):
            x = np.zeros(6*RATE, dtype="f")
            x[::round(60*RATE/bpm)] = 1
            samples.append(x)
        self.assertIn("insufficient_local_tempo", analyze(np.concatenate(samples))["warnings"])


class LocalServer(unittest.TestCase):
    def setUp(self):
        self.server = StudioServer()
        self.thread = threading.Thread(target=self.server.serve_forever, args=(.02,), daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(2)

    def request(self, path, method="GET", headers=None, payload=b""):
        conn = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=4)
        try:
            conn.request(method, path, body=payload, headers=headers or {})
            r = conn.getresponse()
            return r.status, r.read()
        finally:
            conn.close()

    def test_local_only_and_static_allowlist(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")
        self.assertEqual(self.request("/../SKILL.md")[0], 404)
        self.assertEqual(self.request("/", headers={"Host":"outside.invalid"})[0], 403)
        self.assertEqual(self.request("/check", "POST")[0], 403)
        self.assertEqual(self.request("/quit", "POST", {"Origin":"https://outside.invalid",
                         "X-Studio-Key":self.server.key})[0], 403)
        self.assertFalse(self.server.finished)

    def test_embedded_sample_and_review(self):
        key = self.server.key
        headers = {"Origin":self.server.origin, "X-Studio-Key":key}
        self.assertIn(key.encode(), self.request("/")[1])
        data = json.loads(self.request("/start", "POST", headers)[1])
        payload = json.dumps(dict(text=data["example"], lessons=data["lessons"], draft=True)).encode()
        code, body = self.request("/check", "POST", headers, payload)
        self.assertEqual(code, 200)
        d = json.loads(body)
        self.assertFalse(d["blocked"])
        self.assertEqual(len(d["lessons"]["matches"][0]["occurrences"]), 2)
        self.assertIn("source", d["lessons"]["matches"][0]["occurrences"][0])
        self.assertEqual(self.request("/validate", "POST", headers, b"[{}]")[0], 400)
