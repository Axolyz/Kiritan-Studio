import csv, hashlib
import numpy as np
from analysis import Clip, readlab, analyze
from audio import HERE, source_files, resample
from inventory import candidates


def load(name):
    with (HERE / name).open(encoding="utf8") as f:
        return list(csv.DictReader(f))


def prepare(audio, labels, bank, recipe, measure=None, cache=None):
    fixes = {r["boundary_id"]: r["join_s"] for r in load("edits.csv")}
    trims = {r["unit"]: float(r["end_s"]) for r in load("trims.csv")}
    F = {}
    nuclei = []
    for r, x in source_files(audio):
        key = r["clip"]
        if key.endswith("-01"):
            lab = labels / (key[:2] + ".lab")
            if (
                hashlib.sha256(lab.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
                != r["lab_sha256"]
            ):
                raise ValueError(f"{lab} 与指定版本不符，请检查 mono_label 和 Git 版本")
            phones = readlab(lab)
            print(f"[{key[:2]}/50] {lab.name}", flush=True)
        recipe.source(r, x)
        pcm = x.astype(float) / 2**31
        y = measure(pcm) if cache is None else cache[key]
        if (
            y.ndim != 2
            or y.shape[1] != 3
            or abs(len(y) - len(x) / 960) > 1
            or not np.isfinite(y).all()
        ):
            raise ValueError(f"音高缓存格式不正确 {key}")
        if cache is not None:
            from fcpe import energy, downsample

            power = energy(downsample(pcm))
            if not np.array_equal(power.astype(np.float32), y[:, 2]):
                raise ValueError(f"缓存能量与录音不匹配 {key}")
        F[key] = y
        info = dict(clip=key, startFrame=int(r["start"]), endFrame=int(r["end"]))
        rows, _ = analyze(info, phones, Clip(pcm, y), fixes, trims)
        nuclei.extend(rows)
        resample(x, bank / (key + ".wav"))
    assert len(nuclei) == 11028 and len({r["id"] for r in nuclei}) == len(nuclei)

    def records(rows):
        return [
            {
                k: ""
                if v is None
                else str(round(float(v), 7))
                if isinstance(v, (float, np.floating))
                else str(v)
                for k, v in r.items()
            }
            for r in rows
        ]

    nuclei = records(nuclei)
    units = records(candidates(nuclei, F, load))
    return {r["id"]: r for r in nuclei}, {
        r["unit"]: r for r in units if not r["exclude"] and r["kind"] != "END"
    }
