"""Exercise the optional audio path without shipping recordings or a model."""
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import wave

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from chart_review import run

HAS_DSP = all(importlib.util.find_spec(name) for name in ("numpy", "scipy"))
if HAS_DSP:
    import numpy as np
    from audio_review import RATE, decode, describe_window, inspect_audio


class HandStudy(unittest.TestCase):
    def test_same_rhythm_new_gesture(self):
        text = (ROOT/"assets/gesture-ab.draft.txt").read_text(encoding="utf-8")
        d, _ = run(text, draft=True, window=(0, 6), compare=(6, 12))
        self.assertEqual(d["flags"], [])
        self.assertEqual(len(d["comparison"]["shared_offsets_s"]), 16)
        self.assertEqual(d["comparison"]["first_only_offsets_s"], [])
        self.assertEqual(d["comparison"]["second_only_offsets_s"], [])
        self.assertEqual(d["window"]["hands"]["R"]["longest_free_s"], 1.125)
        self.assertEqual(d["second_window"]["hands"]["R"]["longest_free_s"], 1)
        exit_moves = [p for p in d["transfers"] if p["time"] in (3.5, 9.5) and p["hand"] == "L"]
        self.assertEqual([p["gap_s"] for p in exit_moves], [.625, .625])
        self.assertEqual([p["pads"] for p in exit_moves], [["8","8"], ["5","8"]])

    def test_hand_carry_and_unlabelled(self):
        d, plain = run("(120){4}L:7h[1:1],R:2,R:3,,,E", draft=True, window=(.6,1.6))
        self.assertEqual(d["window"]["hands"]["L"]["longest_free_s"], 0)
        self.assertEqual(d["window"]["hands"]["L"]["carry_out_cells"], [1])
        self.assertEqual(d["window"]["hands"]["R"]["new_inputs"], 1)
        self.assertNotIn("hands", run(plain, window=(.6,1.6))[0]["window"])

    def test_handoff_tracks_the_occupied_hand(self):
        d, _ = run("(120){4}L>R:1-4[2:1],,,,E", draft=True, window=(.75,1.25))
        self.assertEqual(d["window"]["hands"]["L"]["longest_free_s"], .5)
        self.assertEqual(d["window"]["hands"]["R"]["longest_free_s"], 0)


@unittest.skipUnless(HAS_DSP, "optional NumPy and SciPy missing")
class AudioReview(unittest.TestCase):
    def test_missing_window_or_audio(self):
        with self.assertRaisesRegex(ValueError, "requires --window"):
            inspect_audio("missing.wav", {}, None)
        for start, end in ((-1,1), (0,.09), (0,61), (0,float("nan"))):
            with self.assertRaisesRegex(ValueError, "0.1 to 60"):
                decode("missing.wav", start, end)
        with self.assertRaisesRegex(ValueError, "local audio"):
            decode("missing.wav", 0, 1)

    def test_time_origin_and_offset(self):
        # Single impulses are numerical test inputs. No playback or rendering.
        data = np.zeros(RATE * 2, dtype="f")
        data[RATE] = 1
        d, _ = run("&first=4.5\n&inote_5=(120){4}1-4[4:1],,,E")
        with patch("audio_review.decode", return_value=(data, 4.)):
            w = describe_window(None, (4.5, 5.6), d["events"], [5., 5.5])
        self.assertTrue(w["usable_signal"])
        self.assertLess(abs(w["cue_peaks"][0]["peak_minus_cue_ms"]), 35)
        self.assertIsNone(w["cue_peaks"][1]["peak"])
        self.assertIn("launch", [x["action"] for x in w["highlights"][0]["nearby"]])
        self.assertAlmostEqual(sum(w["band_power_share"].values()), 1., places=3)
        self.assertAlmostEqual(w["percussive_share"] + w["sustained_share"], 1.)

    def test_silent_cut_with_loud_neighbours(self):
        data = np.zeros(2*RATE, dtype="f")
        data[RATE//2-2] = 1
        data[RATE+2] = 1
        with patch("audio_review.decode", return_value=(data, 0.)):
            w = describe_window(None, (.5,1), [], [.5])
        self.assertFalse(w["usable_signal"])
        self.assertEqual(w["highlights"], [])
        self.assertIsNone(w["percussive_share"])
        self.assertIsNone(w["cue_peaks"][0]["peak"])

    @unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg missing")
    def test_silence_and_truncation_via_cli(self):
        with tempfile.TemporaryDirectory() as temp:
            f = Path(temp)/"空白 练习.wav"
            with wave.open(str(f), "wb") as out:
                out.setparams((1,2,RATE,0,"NONE",""))
                out.writeframes(bytes(2*RATE))
            args = [sys.executable, "-B", str(ROOT/"scripts/chart_review.py"),
                    str(ROOT/"assets/gesture-ab.draft.txt"), "--draft", "--audio", str(f),
                    "--window","0",".5","--compare",".5","1","--cue",".2","1"]
            proc = subprocess.run(args, capture_output=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            d = json.loads(proc.stdout)["audio"]
            self.assertEqual(d["outside_window_cues"], [1.])
            self.assertEqual([w["peak_count"] for w in d["windows"]], [0,0])
            with self.assertRaisesRegex(ValueError, "beyond decoded audio"):
                decode(f, .9, 2)

    def test_broken_audio_cannot_export(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp)/"maidata.txt"
            proc = subprocess.run([sys.executable, "-B", str(ROOT/"scripts/chart_review.py"),
                                   str(ROOT/"assets/reprise.draft.txt"), "--draft",
                                   "--audio", str(Path(temp)/"missing.mp3"),
                                   "--window","0","2","--export", str(target)], capture_output=True)
            self.assertEqual(proc.returncode, 2)
            self.assertFalse(target.exists())
