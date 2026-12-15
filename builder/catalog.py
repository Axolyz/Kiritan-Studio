"""Generate the local, file:// friendly take browser from the installed oto."""

from pathlib import Path
import csv, re, json
import numpy as np
from scipy.io import wavfile

h = Path(__file__).resolve().parents[1]


def build(bank):
    kana = {}
    src = (h / "src/JapaneseCVVC.cs").read_text()
    for letters, keys in re.findall(r'Add\("([^"]+)", *"([^"]+)"\)', src):
        kana.update(zip(letters.split(), keys.split(), strict=True))
    for a, b in re.findall(r'\("([きぎにひみりぴ])","([a-z])"\)', src):
        for c, v in zip("ゃゅょ", "auo"):
            kana[a + c] = b + "y" + v
    oto = {}
    for line in (bank / "oto.ini").read_text().splitlines():
        file, tail = line.split("=", 1)
        id, offset, fixed, cut, pre, over = tail.split(",")
        assert id not in oto and float(cut) < 0
        oto[id] = [
            file[:-4],
            round(float(offset), 2),
            round(float(offset) - float(cut), 2),
            float(pre),
        ]
    u = {
        r["alias"]: r
        for r in csv.DictReader((bank / "units.tsv").open(), delimiter="\t")
        if not r["alias"].startswith("VC-")
    }
    takes = []
    prev = None
    groups = {key: [] for key in u}
    for alias in oto:
        key = alias[-10:] if alias[-10:] in u else alias[-9:]
        if key in groups:
            groups[key].append(alias)
    for id, r in u.items():
        variants = groups[id]
        assert id in variants
        clip, a, b, pre = oto[id]
        if prev != clip:
            rate, wav = wavfile.read(bank / (clip + ".wav"), mmap=True)
            prev = clip
        y = wav[round((a + pre) * rate / 1000) : round(b * rate / 1000)].astype(float)
        assert len(y) >= 16
        levels = [
            round(float(10 * np.log10(np.mean(q * q) + 0.01)), 1)
            for q in np.array_split(y, 16)
        ]
        curve = [max(-36, round(v - max(levels))) for v in levels]
        alts = []
        for v in variants:
            tag = v[: -len(id)].rstrip("-")
            assert v.endswith(id)
            alts.append([tag, *oto[v][:3]])
        takes.append(
            [
                id,
                r["key"],
                round(float(r["midi"]), 2),
                round(float(r["usable_ms"])),
                r["before"],
                round(float(r["strength"]), 2),
                curve,
                alts,
            ]
        )
    assert len(takes) == len(u)
    takes.sort(key=lambda item: (item[1], float(u[item[0]]["midi"])))
    for v, (clip, a, b, pre) in oto.items():
        if v.startswith(("K-", "J-")):
            key = (
                v[2:]
                if v.startswith("J-")
                else ("che" if v.startswith("K-08") else "pyu")
            )
            takes.append([v, key, None, None, "", None, [], [["", clip, a, b]]])
    data = {"kana": kana, "items": takes}
    (bank / "takes.js").write_text(
        "const catalog="
        + json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        + ";\n",
        newline="\n",
        encoding="utf8",
    )
    print(len(u), len(takes), len(kana))
