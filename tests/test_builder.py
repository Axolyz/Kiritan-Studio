import unittest, sys, wave, tempfile
from unittest.mock import patch
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "builder"))
import audio, pitch, inventory


class Builder(unittest.TestCase):
    def test_tone(self):
        y = pitch.measure(0.2 * np.sin(2 * np.pi * 330 * np.arange(96000) / 96000))
        self.assertEqual(y.shape, (100, 3))
        self.assertLess(abs(np.median(y[:, 0]) - 330), 1)
        self.assertFalse(pitch.reliable(pitch.measure(np.zeros(96000))).any())

    def test_stable(self):
        y = np.tile([330.0, 0.85, 0.02], (100, 1))
        y[30:, 2] = 0.002
        run = pitch.Frames(y).voiced_run(0, 1)
        self.assertAlmostEqual(run["end"], 1)
        self.assertGreater(run["start"], 0.25)
        self.assertLess(run["start"], 0.35)
        self.assertEqual(inventory.split("k", 0.1, 0.16, 0.2), (0.13, "gap"))
        self.assertEqual(inventory.split("k", 0.1, None, 0.2), (0.1, "single_attack"))

    def test_pcm(self):
        with tempfile.TemporaryDirectory() as temp:
            d = Path(temp)
            x = np.array([0, 1, -1, -8388608, 8388607, 0], dtype="<i4")
            with wave.open(str(d / "01.wav"), "wb") as f:
                f.setparams((1, 3, 96000, 0, "NONE", ""))
                f.writeframes(x.view("u1").reshape(-1, 4)[:, :3].tobytes())
            with patch.object(
                audio,
                "clips",
                return_value=[dict(clip="01-01", start=1, end=5, frames=6)],
            ):
                _, pcm = next(audio.source_files(d))
                np.testing.assert_array_equal(pcm, x[1:5] * 256)
                (d / "01.wav").rename(d / "01-01.wav")
                with self.assertRaises(ValueError):
                    next(audio.source_files(d))

    def test_manifest(self):
        rows = audio.clips()
        self.assertEqual(len({r["clip"] for r in rows}), 244)
        self.assertTrue(
            all(0 <= int(r["start"]) < int(r["end"]) <= int(r["frames"]) for r in rows)
        )
