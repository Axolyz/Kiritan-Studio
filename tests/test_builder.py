import unittest, sys, wave, tempfile
from unittest.mock import patch
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "builder"))
import audio, pitch, inventory, fcpe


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
        self.assertAlmostEqual(run["start"], 0.32)
        self.assertEqual(inventory.split("k", 0.1, 0.16, 0.2), (0.13, "gap"))
        self.assertEqual(inventory.split("k", 0.1, None, 0.2), (0.1, "single_attack"))

    def test_reliable_and_sustain_are_distinct(self):
        y = np.tile([440.0, 0.5, 1.0], (10, 1))
        y[:3, 2] = [1e-10, 0.001, 0.0064]
        frames = pitch.Frames(y)
        self.assertEqual(pitch.reliable(y)[:3].tolist(), [False, True, True])
        self.assertFalse(frames.voiced[:3].any())
        self.assertIsNone(frames.voiced_run(0.035, 0.055))
        run = frames.voiced_run(0.035, 0.056)
        self.assertAlmostEqual(run["start"], 0.035)
        self.assertAlmostEqual(run["end"], 0.056)
        self.assertEqual(frames.pitch(0.035, 0.055), (69, 0))
        self.assertEqual(frames.pitch(0.035, 0.054), (None, None))

    def test_fcpe_shapes_and_edge_bins(self):
        mel, power = fcpe.features(np.full(2 * 960 + 800, 0.25))
        self.assertEqual(mel.shape, (2, 128))
        self.assertTrue(np.isfinite(mel).all())
        latent = np.zeros((2, 360), dtype=np.float32)
        latent[0, 0] = latent[1, -1] = 0.75
        result = fcpe.decode(latent, power)
        np.testing.assert_allclose(
            result, [[32.7, 0.75, 0.0625], [1975.5, 0.75, 0.0625]], rtol=1e-6
        )
        with self.assertRaises(ValueError):
            fcpe.decode(latent[:1], power)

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
