"""Pack only the enumerated public inputs and locally built binaries."""

import hashlib
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

root = Path(__file__).resolve().parent


def files(platform):
    paths = """README.md LICENSE docs/Architecture.md docs/Guide.md Check.ustx requirements.txt
    presets/Basic.txt presets/CV.txt presets/Standard.txt settings/Settings.txt settings/Notices.txt
    src/JapaneseCVVC.cs src/bin/Release/net10.0/KiritanCVVC.dll
    builder/build.py builder/audio.py builder/analysis.py builder/pitch.py builder/prepare.py
    builder/inventory.py builder/bank.py builder/catalog.py builder/verify.py builder/Takes.html
    builder/clips.csv builder/listening.csv builder/edits.csv builder/trims.csv""".split()
    if platform == "Windows-x64":
        paths += ["Build.cmd", "settings/bin/KiritanSettings.exe"]
    elif platform == "macOS":
        paths += [
            "Build.command",
            "builder/Settings.command",
            "settings/bin/KiritanSettings-macOS",
        ]
    else:
        raise ValueError(platform)
    return paths


def archive(platform, dist):
    title = "Kiritan-Studio-" + platform
    path = dist / (title + ".zip")
    with ZipFile(path, "w", ZIP_DEFLATED, compresslevel=9) as z:
        for name in files(platform):
            f = root / name
            assert not f.is_symlink() and f.is_file(), f
            raw = f.read_bytes()
            assert (
                b"/Users/" not in raw and b"/home/" not in raw and b"RIFF" != raw[:4]
            ), name
            if name.endswith(".cmd"):
                raw = raw.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
            if name.endswith(".cmd"):
                z.writestr(title + "/" + name, raw)
            else:
                z.write(f, title + "/" + name)
    with ZipFile(path) as z:
        assert z.testzip() is None
        assert len(set(n.lower() for n in z.namelist())) == len(files(platform))
    return path


if __name__ == "__main__":
    dist = root / "dist"
    dist.mkdir(exist_ok=True)
    with (dist / "SHA256SUMS").open("w", encoding="ascii", newline="\n") as out:
        for target in ["Windows-x64", "macOS"]:
            path = archive(target, dist)
            print(
                hashlib.sha256(path.read_bytes()).hexdigest(),
                path.name,
                sep="  ",
                file=out,
            )
