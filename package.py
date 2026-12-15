"""Produce a single, allowlisted Windows x64 and macOS public build kit."""

import hashlib
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

root = Path(__file__).resolve().parent
VERSION = "0.1.1"
FILES = """README.md LICENSE docs/Architecture.md docs/Guide.md Check.ustx requirements.txt
    presets/Basic.txt presets/CV.txt presets/Standard.txt settings/Settings.txt settings/Notices.txt
    src/JapaneseCVVC.cs src/bin/Release/net10.0/KiritanCVVC.dll
    builder/build.py builder/audio.py builder/analysis.py builder/pitch.py builder/prepare.py
    builder/inventory.py builder/bank.py builder/catalog.py builder/verify.py builder/Takes.html
    builder/clips.csv builder/listening.csv builder/edits.csv builder/trims.csv
    Build.cmd Build.command builder/Settings.command
    settings/bin/KiritanSettings.exe settings/bin/KiritanSettings-macOS""".split()


def add_file(z, title, name):
    path = root / name
    if not path.is_file() or path.is_symlink():
        raise ValueError(name)
    raw = path.read_bytes()
    if b"/Users/" in raw or b"/home/" in raw or raw.startswith(b"RIFF"):
        raise ValueError(name)
    if name.endswith(".cmd"):
        raw = raw.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
    member = title + "/" + name
    z.writestr(member, raw)
    executable = name.endswith((".command", "KiritanSettings-macOS"))
    info = z.getinfo(member)
    info.create_system = 3
    info.external_attr = (0o100755 if executable else 0o100644) << 16


def archive(dist):
    title = "Kiritan-Studio-v" + VERSION
    path = dist / (title + ".zip")
    with ZipFile(path, "w", ZIP_DEFLATED, compresslevel=9) as z:
        for name in FILES:
            add_file(z, title, name)
    with ZipFile(path) as z:
        if z.testzip() or len({n.lower() for n in z.namelist()}) != len(FILES):
            raise ValueError("Invalid ZIP or duplicate names")
    return path


if __name__ == "__main__":
    dist = root / "dist" / ("v" + VERSION)
    dist.mkdir(parents=True, exist_ok=True)
    path = archive(dist)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    (dist / "SHA256SUMS").write_text(f"{digest}  {path.name}\n", encoding="ascii", newline="\n")
    print(path)
