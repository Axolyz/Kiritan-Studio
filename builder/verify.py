import csv, wave


def verify(bank):
    lengths = {}
    for p in bank.glob("*.wav"):
        with wave.open(str(p), "rb") as w:
            assert (w.getnchannels(), w.getsampwidth(), w.getframerate()) == (
                1,
                2,
                44100,
            ), p
            lengths[p.name] = w.getnframes() / 44.1
    aliases = set()
    for line in (bank / "oto.ini").read_text().splitlines():
        name, params = line.split("=")
        key, *values = params.split(",")
        start, fixed, cut, pre, ov = map(float, values)
        assert key not in aliases and name in lengths, line
        assert (
            0 <= ov <= pre + 0.001
            and start >= 0
            and (key.startswith("VC-") or pre <= fixed + 0.001)
            and 0 <= fixed < -cut
            and start - cut <= lengths[name] + 0.05
        ), line
        aliases.add(key)
    assert aliases == set((bank / "variants.txt").read_text().splitlines())
    with (bank / "units.tsv").open() as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    assert rows and all(
        r["alias"] in aliases
        and r["solo"] in aliases
        and float(r["usable_ms"]) > 0
        and len(r) == 22
        for r in rows
    )
    print(f"检查通过 · {len(lengths)} WAV / {len(rows)} 候选 / {len(aliases)} 别名")
