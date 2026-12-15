import subprocess
from pathlib import Path

root = Path(subprocess.check_output(["go", "env", "GOROOT"], text=True).strip())
base = (
    Path(subprocess.check_output(["go", "env", "GOPATH"], text=True).strip())
    / "pkg/mod"
)
d = {"Go": root}
for target in ("KiritanSettings.exe", "KiritanSettings-macOS"):
    for line in subprocess.check_output(
        ["go", "version", "-m", "bin/" + target], text=True
    ).splitlines():
        a = line.split()
        if a and a[0] == "dep":
            name, v = a[1:3]
            folder = base / (name + "@" + v)
            d[name + " " + v] = folder
with open("Notices.txt", "w") as out:
    for name, folder in d.items():
        files = [
            p
            for p in folder.iterdir()
            if p.is_file()
            and p.name.lower().startswith(("license", "copying", "notice"))
        ]
        # Both mattn modules use the same author's MIT terms. localereader declares them in README.
        if not files and name.startswith("github.com/mattn/go-localereader "):
            assert "MIT" in (folder / "README.md").read_text()
            files = [next(folder.parent.glob("go-isatty@*/LICENSE"))]
        assert files, name
        print(name + "\n", file=out)
        for f in files:
            print(f.read_text(), file=out)
