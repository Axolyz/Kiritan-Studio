import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "builder"))
import build
import package


class Packaging(unittest.TestCase):
    def test_universal_kit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("Import.exe", "Import-macOS", "private.wav"):
                (root / name).write_bytes(b"test")
            path = root / "quick.zip"
            package.archive(path, root, b"kit")
            with ZipFile(path) as z:
                files = {f.filename.split("/", 1)[1]: f for f in z.infolist()}
                self.assertEqual(
                    set(files),
                    {
                        "Import.exe",
                        "Import-macOS",
                        "Import.command",
                        "README.txt",
                        "Install.txt",
                        "LICENSE",
                        "Notices.txt",
                        "Studio.kit",
                    },
                )
                self.assertEqual(z.read(files["Studio.kit"]), b"kit")
                for f in ["Import.command", "Import-macOS"]:
                    self.assertTrue(files[f].external_attr >> 16 & 0o111)

    def test_exclude_private_data(self):
        with ZipFile(io.BytesIO(), "w") as z:
            for name, data in [
                ("x." + s, b"_") for s in ("WAV", "npz", "lab", "onnx")
            ] + [
                ("x", b"RIFFdata"),
                ("paths", b"/Users/example"),
                ("paths", b"/home/example"),
            ]:
                with self.subTest(name=name), self.assertRaises(ValueError):
                    package.add(z, name, data)

    def test_reject_alternate_pitch_and_changed_plan(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(package, "check"):
            root = Path(tmp)
            for method, reason in [
                ("autocorrelation", "requires FCPE"),
                ("fcpe-cache", "differs"),
            ]:
                (root / "recipe.json").write_text(
                    json.dumps({"method": method, "clips": []})
                )
                with self.assertRaisesRegex(ValueError, reason):
                    package.make_kit(root)

    def test_platform_settings(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for f in [
                "builder/Settings.command",
                "settings/bin/KiritanSettings.exe",
                "settings/bin/KiritanSettings-macOS",
            ]:
                (root / f).parent.mkdir(parents=True, exist_ok=True)
                (root / f).touch()
            with (
                patch.object(build, "ROOT", root),
                patch.object(build, "HERE", root / "builder"),
            ):
                for system, expected in [
                    ("win32", {"KiritanSettings.exe"}),
                    ("darwin", {"KiritanSettings-macOS", "Settings.command"}),
                ]:
                    singer = root / system
                    singer.mkdir()
                    build.install_settings(singer, system)
                    self.assertEqual({f.name for f in singer.iterdir()}, expected)
                if os.name == "posix":
                    self.assertTrue(
                        (singer / "Settings.command").stat().st_mode & 0o111
                    )

    @unittest.skipUnless(
        os.getenv("KIRITAN_BUILD") and os.getenv("KIRITAN_AUDIO"),
        "requires local Full build, Quick ZIP and PCM",
    )
    def test_release_roundtrip(self):
        kit = package.make_kit(Path(os.environ["KIRITAN_BUILD"]))
        path = (
            package.ROOT / "dist" / ("v" + package.VERSION) / (package.TITLE + ".zip")
        )
        with tempfile.TemporaryDirectory() as tmp:
            with ZipFile(path) as z:
                self.assertEqual(z.read(package.TITLE + "/Studio.kit"), kit)
                z.extractall(tmp)
            folder = Path(tmp) / package.TITLE
            exe = folder / ("Import.exe" if sys.platform == "win32" else "Import-macOS")
            exe.chmod(0o755)
            out = folder / "output"
            subprocess.run(
                [exe, os.environ["KIRITAN_AUDIO"], out],
                check=True,
                stdout=subprocess.DEVNULL,
            )
            package.check(out / package.SINGER)
            self.assertFalse((out / "recipe.json").exists())
