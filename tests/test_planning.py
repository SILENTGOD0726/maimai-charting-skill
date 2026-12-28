"""Regression tests for starting with audio, localizing issues and reusing lessons."""
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import wave

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from chart_review import run
from project_lessons import match_lessons
from audio_plan import analyze

HAS_DSP = all(importlib.util.find_spec(name) for name in ("numpy", "scipy"))
if HAS_DSP:
    import numpy as np
    from audio_review import RATE


@unittest.skipUnless(HAS_DSP, "optional signal processing dependencies missing")
class Planning(unittest.TestCase):
    @staticmethod
    def impulses(bpm=120, seconds=30, delay=.23):
        data = np.zeros(RATE*seconds, dtype="f")
        data[(np.arange(delay, seconds, 60/bpm)*RATE).astype(int)] = .8
        return data

    def test_estimate_keeps_pickup_and_last_partial_group(self):
        for bpm in (120, 156, 180):
            report = analyze(self.impulses(bpm))
            self.assertAlmostEqual(report["grid"]["bpm"], bpm, delta=.1)
            self.assertAlmostEqual(report["grid"]["anchor_s"], .23, delta=.015)
            spans = report["spans"]
            self.assertEqual(spans[0]["start_s"], 0)
            self.assertEqual(spans[-1]["end_s"], 30)
            self.assertEqual([s["end_s"] for s in spans[:-1]], [s["start_s"] for s in spans[1:]])
            self.assertEqual(len(report["checkpoints"]), 3)

    def test_known_anchor_does_not_replace_measured_candidates(self):
        result = analyze(self.impulses(), bpm=120, anchor=17.23)
        self.assertEqual(result["grid"]["anchor_s"], 17.23)
        self.assertEqual(result["grid"]["bpm_source"], "provided")
        self.assertEqual(result["tempo_candidates"][0]["bpm"], 120)
        self.assertIn(17.23, [s["start_s"] for s in result["spans"]])
        self.assertTrue(all(abs(c["phase_delta_ms"]) < 15 for c in result["checkpoints"]))

    def test_half_beat_shift_is_not_silently_corrected(self):
        x = self.impulses()
        x[10*RATE:20*RATE] = self.impulses(seconds=10, delay=.48)
        result = analyze(x, 120, .23)
        self.assertEqual(result["grid"]["anchor_s"], .23)
        self.assertEqual([c["possible_offbeat"] for c in result["checkpoints"]], [False, True, False])
        self.assertIn("possible_offbeat_accent", result["warnings"])

    def test_variable_tempo_prompts_local_review(self):
        x = np.concatenate([self.impulses(bpm, seconds=12) for bpm in (120, 180, 120)])
        result = analyze(x, 120)
        self.assertIn("local_tempo_disagreement", result["warnings"])
        doubled = analyze(self.impulses(), 240)
        self.assertIn("verify_half_or_double_time", doubled["warnings"])

    def test_no_candidate_for_silence_or_insufficient_evidence(self):
        for data in (np.zeros(10*RATE), self.impulses(bpm=30, seconds=9)):
            result = analyze(data)
            self.assertIsNone(result["grid"])
            self.assertFalse(result["tempo_candidates"])
            self.assertIn("insufficient_onsets", result["warnings"])

    def test_repeated_rhythm_without_claiming_a_chorus(self):
        from audio_plan import listening_pairs
        shape = np.zeros(800)
        shape[[0,50,100,125,200,375,400,450,675,750]]=1
        x = np.r_[shape,np.zeros(800),shape*.7]
        pairs = listening_pairs(x,x*x,0,.5)
        self.assertEqual((pairs[0]["a_s"],pairs[0]["b_s"]),(0.,16.))
        self.assertAlmostEqual(pairs[0]["level_change_db"],-3.1,places=1)
        x = np.zeros(2400)
        x[::50]=1
        self.assertEqual(listening_pairs(x,x,0,.5),[])

    def test_validation(self):
        samples = self.impulses(seconds=10)
        for bpm, anchor in [(None, 0), (0, None), (float("nan"), None),
                            (120, -1), (120, 10), (120, float("inf"))]:
            with self.assertRaises(ValueError):
                analyze(samples, bpm, anchor)
        for samples in (samples[:RATE], np.broadcast_to(0., (901*RATE,))):
            with self.assertRaises(ValueError):
                analyze(samples)

    @unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg not installed")
    def test_actual_cli_no_chart_or_writes(self):
        with tempfile.TemporaryDirectory() as directory:
            f = Path(directory)/"时间测试 音频.wav"
            with wave.open(str(f), "wb") as out:
                out.setparams((1, 2, RATE, 0, "NONE", ""))
                out.writeframes((self.impulses()*20000).astype("<i2").tobytes())
            cmd = [sys.executable, "-B", str(ROOT/"scripts/audio_plan.py"), str(f)]
            result = subprocess.run(cmd, capture_output=True, cwd=directory)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["grid"]["bpm"], 120)
            self.assertEqual(list(Path(directory).iterdir()), [f])


class SourcesAndLessons(unittest.TestCase):
    def test_source_locates_cells_after_bom_and_other_difficulty(self):
        source = "\ufeff&title=例\r\n&first=0.2\r\n&inote_4=(120){4}2,E\r\n&inote_5=\r\n  (120){16}1,\r\n   1,,,E"
        d, _ = run(source, difficulty=5)
        f = d["flags"][0]
        self.assertEqual(f["code"], "repeat_or_overlap")
        self.assertEqual([(p["line"],p["column"]) for p in f["source"]], [(5,3),(6,4)])
        self.assertAlmostEqual(f["source"][1]["cell_s"], .325)

    def test_cell_position_with_inline_metadata_and_delayed_tail(self):
        d, _ = run("&inote_5=(120){4}1-4[4:1],,4,,E")
        f = next(f for f in d["flags"] if f["code"] == "near_tail")
        self.assertEqual(f["source"][0]["column"], 10)
        self.assertEqual(f["source"][0]["cell_s"], 0.)
        self.assertEqual(f["time"], 1.)

    def test_retest_matches_both_endings_even_without_flags(self):
        report, _ = run((ROOT/"assets/gesture-ab.draft.txt").read_text("utf8"), draft=True)
        self.assertEqual(report["flags"], [])
        r = match_lessons(report, ROOT/"assets/lessons.example.json")
        self.assertEqual(r["skipped"], ["tail-before-pair"])
        rows = r["matches"][0]["occurrences"]
        self.assertEqual([(i["time"],i["last_pad"],i["taps"]) for i in rows],
                         [(3.5,"8",8),(9.5,"5",8)])
        self.assertEqual(report["flags"], [])

    def check_rows(self, rows, chart):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/"local.json"
            path.write_text(json.dumps(rows), encoding="utf8")
            before = path.read_bytes()
            d, _ = run(chart)
            result = match_lessons(d, path)
            self.assertEqual(before, path.read_bytes())
            return result

    def test_skip_refuted_mark_unavailable_and_track_slide_exit(self):
        rows = [dict(id=c, trigger=c, status="retested", check="verify", evidence="test")
                for c in ("slide_into_pair","hand_overlap","path_contact","near_tail")]
        rows[-1]["status"] = "rejected"
        r = self.check_rows(rows, "(120){4}1-4[4:1],,4/7,,,E")
        self.assertEqual(r["skipped"], ["near_tail"])
        self.assertEqual(r["unavailable"], ["hand_overlap","path_contact"])
        self.assertEqual(r["matches"][0]["occurrences"][0]["gap_s"], 0)

    def test_bad_records_fail_closed(self):
        row = dict(id="a", trigger="hand_overlap", status="retested", check="test", evidence="test")
        for records in ([row,row], [dict(row, trigger="other")], [dict(row, status="unverified")],
                        [dict(row, evidence="")], [dict(row, extra="unknown")], {}):
            with self.assertRaises(ValueError):
                self.check_rows(records, "(120){4}1,,E")

    def test_lessons_cli_retains_blocked_exit_and_no_export(self):
        with tempfile.TemporaryDirectory() as directory:
            draft = Path(directory)/"draft.txt"
            draft.write_text("(120){4}L:1/L:2,,E", encoding="utf8")
            target = Path(directory)/"out.txt"
            result = subprocess.run([sys.executable, "-B", str(ROOT/"scripts/chart_review.py"),
                str(draft), "--draft", "--lessons", str(ROOT/"assets/lessons.example.json"),
                "--export", str(target)], capture_output=True)
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertFalse(target.exists())
            self.assertIn("lessons", json.loads(result.stdout))
