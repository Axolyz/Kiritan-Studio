"""Check the initial reference singer, independent of OS-specific tools."""

import argparse
import hashlib
import json
from pathlib import Path

REFERENCE = Path(__file__).with_name("reference.json")
INDEX = ("oto.ini", "units.tsv", "variants.txt", "takes.js")


def fingerprint(bank):
    def sha(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    waves = {p.name: sha(p) for p in sorted(bank.glob("*.wav"))}
    table = json.dumps(waves, sort_keys=True, separators=(",", ":")).encode("ascii")
    return {
        "count": len(waves),
        "wav_sha256": hashlib.sha256(table).hexdigest(),
        **{n: sha(bank / n) for n in INDEX},
    }


def check(bank):
    expected = json.loads(REFERENCE.read_text(encoding="ascii"))
    actual = fingerprint(bank)
    errors = [k for k in expected if actual.get(k) != expected[k]]
    if errors:
        raise ValueError("与参考声库不一致 · " + ", ".join(errors))
    print("参考一致 · 530 WAV / oto.ini / units.tsv / variants.txt / takes.js")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("singer", type=Path)
    check(parser.parse_args().singer)
