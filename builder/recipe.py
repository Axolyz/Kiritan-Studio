"""Record import instructions as the reference bank is built. No PCM is serialized."""

import hashlib
import json
import numpy as np
from scipy.signal import firwin, sosfilt_zi


def digest(data):
    return hashlib.sha256(data).hexdigest()


class Recipe:
    def __init__(self, method):
        self.method = method
        self.clips = {}
        self.joins = []
        self.sos = None

    def source(self, row, pcm):
        raw = pcm.view(np.uint8).reshape(-1, 4)[:, 1:].tobytes()
        self.clips[row["clip"]] = dict(
            name=row["clip"],
            first=int(row["start"]),
            last=int(row["end"]),
            frames=int(row["frames"]),
            sha=digest(raw),
            links=[],
            air=[],
        )

    def write(self, stage, bank):
        plan = dict(
            method=self.method,
            fir=(firwin(6401, 1 / 320, window=("kaiser", 5.0)) * 147).tolist(),
            sos=self.sos.tolist(),
            zi=sosfilt_zi(self.sos).tolist(),
            clips=list(self.clips.values()),
            joins=self.joins,
            expected={
                p.name: digest(p.read_bytes()) for p in sorted(bank.glob("*.wav"))
            },
        )
        (stage / "recipe.json").write_text(
            json.dumps(plan, separators=(",", ":"), allow_nan=False), encoding="ascii"
        )
