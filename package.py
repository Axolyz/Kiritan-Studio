"""Build the one Quick distribution on macOS from a verified Full build."""

import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from builder.check_reference import check, INDEX

ROOT = Path(__file__).resolve().parent
QUICK = ROOT / "quick"
VERSION = "0.2.0"
RECIPE_SHA256 = "c268cb28ca1580dcb76957eb8ac4c65e993534aaedcc996ce809602095e179fd"
SINGER = "Singers/Kiritan-CVVC"
TITLE = f"Kiritan-Studio-v{VERSION}"
# Never recurse into a build or singer directory. Only these entries may ship.
SHARED = {
    "Check.ustx": "Check.ustx",
    "README.txt": "quick/Install.txt",
    "Plugins/KiritanCVVC.dll": "src/bin/Release/net10.0/KiritanCVVC.dll",
    "LICENSE": "LICENSE",
}
TOOLS = {
    "KiritanSettings.exe": "settings/bin/KiritanSettings.exe",
    "KiritanSettings-macOS": "settings/bin/KiritanSettings-macOS",
    "Settings.command": "builder/Settings.command",
    "Settings.txt": "settings/Settings.txt",
    "Notices.txt": "settings/Notices.txt",
    "Guide.md": "docs/Guide.md",
    "Takes.html": "builder/Takes.html",
    "weights.txt": "presets/Standard.txt",
    **{f"presets/{p}.txt": f"presets/{p}.txt" for p in ("Basic", "Standard", "CV")},
}


def add(z, name, data, execute=False):
    if isinstance(data, Path):
        if data.is_symlink():
            raise ValueError(data)
        data = data.read_bytes()
    if (
        data.startswith(b"RIFF")
        or name.lower().endswith((".wav", ".npz", ".onnx", ".lab"))
        or b"/Users/" in data
        or b"/home/" in data
    ):
        raise ValueError(f"Unexpected input: {name}")
    info = ZipInfo(name)
    info.create_system = 3
    info.external_attr = (0o100755 if execute else 0o100644) << 16
    z.writestr(info, data, compress_type=ZIP_DEFLATED, compresslevel=9)


def make_kit(build):
    singer = build / SINGER
    check(singer)
    recipe = json.loads((build / "recipe.json").read_text(encoding="ascii"))
    if recipe.pop("method") not in {"fcpe", "fcpe-cache"}:
        raise ValueError("Quick requires FCPE")
    canonical = json.dumps(
        recipe, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()
    if hashlib.sha256(canonical).hexdigest() != RECIPE_SHA256:
        raise ValueError("Import plan differs from the reviewed release")
    stream = io.BytesIO()
    with ZipFile(stream, "w") as z:
        add(z, "recipe.json", canonical)
        for name, path in SHARED.items():
            add(z, name, ROOT / path)
        for name, path in TOOLS.items():
            add(z, SINGER + "/" + name, ROOT / path)
        for name in (*INDEX, "character.yaml", "character.txt"):
            add(z, SINGER + "/" + name, singer / name)
    return stream.getvalue()


def compile_importers(folder, digest):
    for target, arch, out in [
        ("windows", "amd64", "Import.exe"),
        ("darwin", "amd64", "Intel"),
        ("darwin", "arm64", "Apple"),
    ]:
        env = dict(os.environ, CGO_ENABLED="0", GOOS=target, GOARCH=arch)
        subprocess.run(
            [
                "go",
                "build",
                "-trimpath",
                "-buildvcs=false",
                "-ldflags",
                f"-s -w -buildid= -X main.kitDigest={digest}",
                "-o",
                folder / out,
                ".",
            ],
            cwd=QUICK,
            env=env,
            check=True,
        )
    mac = folder / "Import-macOS"
    subprocess.run(
        ["lipo", "-create", folder / "Apple", folder / "Intel", "-output", mac],
        check=True,
    )
    subprocess.run(["codesign", "--force", "-s", "-", mac], check=True)
    subprocess.run(["codesign", "--verify", "--all-architectures", mac], check=True)


def archive(path, folder, kit):
    with ZipFile(path, "w") as z:
        for name in (
            "Import.exe",
            "Import-macOS",
            "Import.command",
            "README.txt",
            "Install.txt",
            "LICENSE",
            "Notices.txt",
        ):
            src = (
                ROOT
                if name == "LICENSE"
                else ROOT / "settings"
                if name == "Notices.txt"
                else QUICK
                if name.endswith((".command", ".txt"))
                else folder
            )
            add(z, TITLE + "/" + name, src / name, name.startswith("Import"))
        add(z, TITLE + "/Studio.kit", kit)
    with ZipFile(path) as z:
        if z.testzip() or len(z.namelist()) != len(
            set(n.casefold() for n in z.namelist())
        ):
            raise ValueError("Invalid ZIP")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--build", type=Path, default=ROOT / "output")
    args = parser.parse_args()
    kit = make_kit(args.build)
    dist = ROOT / "dist" / ("v" + VERSION)
    dist.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=dist) as temp:
        folder = Path(temp)
        compile_importers(folder, hashlib.sha256(kit).hexdigest())
        path = dist / (TITLE + ".zip")
        archive(folder / path.name, folder, kit)
        (folder / path.name).replace(path)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    (dist / "SHA256SUMS").write_text(
        f"{digest}  {path.name}\n", encoding="ascii", newline="\n"
    )
    print(path)
