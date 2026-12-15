from pathlib import Path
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
            for name in package.FILES:
                f = root / name
                f.parent.mkdir(exist_ok=True, parents=True)
                f.write_bytes(b"test\n")
            (root / "private.wav").write_bytes(b"RIFF")
            with patch.object(package, "root", root):
                path = package.archive(root)
            with ZipFile(path) as z:
                files = {f.filename.split("/", 1)[1]: f for f in z.infolist()}
                self.assertNotIn("private.wav", files)
                self.assertIn(b"\r\n", z.read(files["Build.cmd"]))
                for f in ["Build.command", "builder/Settings.command", "settings/bin/KiritanSettings-macOS"]:
                    self.assertTrue(files[f].external_attr >> 16 & 0o111)
                self.assertIn("settings/bin/KiritanSettings.exe", files)
            with patch.object(build, "ROOT", root), patch.object(build, "HERE", root / "builder"):
                for system, expected in [
                    ("win32", {"KiritanSettings.exe"}),
                    ("darwin", {"KiritanSettings-macOS", "Settings.command"}),
                ]:
                    singer = root / system
                    singer.mkdir()
                    build.install_settings(singer, system)
                    self.assertEqual({f.name for f in singer.iterdir()}, expected)
                self.assertTrue((singer / "Settings.command").stat().st_mode & 0o111)
