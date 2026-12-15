"""Assemble aliases and features from a clean working directory."""

from collections import defaultdict
import csv
import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, sosfiltfilt
from prepare import load


def build(bank, N, u, recipe):
    units = list(u.values())
    nuclei = N
    lengths = {
        p.stem: len(wavfile.read(p, mmap=True)[1]) / 44100 for p in bank.glob("*.wav")
    }
    PLUGIN = "Kiritan.JapaneseCVVC"
    oto = {}
    index = []
    for r in units:
        alias = r["unit"]
        start, solo, anchor, end = (
            float(r[k + "_s"]) for k in ("start", "solo_start", "anchor", "end")
        )
        clip = r["clip"]
        is_vc = r["kind"] == "VC"
        if not is_vc:
            core = nuclei[r["source"]]
            end = min(end, float(core["stretch_end_s"]))
            fixed = max(anchor, float(core["stretch_start_s"]))

        def entry(name, begin):
            offset = begin * 1000
            length = end * 1000 - offset
            pre = anchor * 1000 - offset
            if is_vc:
                # Keep a short vowel lead-in, then preserve the recorded closure or fricative.
                overlap = pre * 0.68
                consonant = min(pre, length - 8)
            else:
                overlap = (
                    min(8, pre * 0.4)
                    if r["style"] == "crossfade"
                    else min(4, pre * 0.3)
                )
                consonant = fixed * 1000 - offset
            assert (
                name not in oto
                and 0 <= begin <= anchor <= end <= lengths[clip] + 0.00003
            )
            assert 0 <= overlap <= pre <= length and 0 <= consonant < length
            oto[name] = (
                f"{clip}.wav={name},{offset:.3f},{consonant:.3f},{-length:.3f},{pre:.3f},{overlap:.3f}"
            )

        entry(alias, max(start, anchor - 0.055) if is_vc else start)
        alone = alias
        if not is_vc and start - solo > 0.00001:
            alone = "S-" + alias
            entry(alone, solo)
        index.append(
            [alias, alone]
            + [
                r[k]
                for k in (
                    "key",
                    "clip",
                    "start_s",
                    "anchor_s",
                    "end_s",
                    "release_s",
                    "midi",
                    "usable_ms",
                    "style",
                    "before",
                    "spread_cent",
                    "color_drift",
                    "flags",
                )
            ]
        )
    (bank / "character.txt").write_text(
        "name=Kiritan-CVVC\nvoice=東北きりたん歌唱データベース ©SSS\n"
    )
    (bank / "character.yaml").write_text(
        f"name: Kiritan-CVVC\ntext_file_encoding: utf-8\ndefault_phonemizer: {PLUGIN}\nuse_filename_as_alias: false\n"
    )
    (bank / "oto.ini").write_text("\n".join(oto.values()) + "\n")
    (bank / "units.tsv").write_text(
        "alias\tsolo\tkey\tclip\tstart_s\tanchor_s\tend_s\trelease_s\tmidi\tusable_ms\tstyle\tbefore\tspread_cent\tcolor_drift\tflags\n"
        + "".join("\t".join(row) + "\n" for row in index)
    )
    oto = (bank / "oto.ini").read_text().splitlines()
    items = {}
    for line in oto:
        wav, s = line.split("=")
        k, *x = s.split(",")
        items[k] = (wav, list(map(float, x)))

    def label(i, d):
        return N.get(i[:3] + str(int(i[3:]) + d).zfill(4))

    from io import StringIO

    with (
        StringIO((bank / "units.tsv").read_text()) as src,
        (bank / "units.tsv").open("w") as out,
    ):
        out.write(next(src).rstrip("\n") + "\tlead_ms\tconsonant_ms\tfollowing\n")
        for line in src:
            raw, solo = line.split("\t")[:2]
            a = u[raw]
            k = a["source"]
            kind = a["kind"]
            pad = duration = 0
            following = ""
            if kind == "VC":
                nx = label(k, 2)
                assert nx["clip"] == a["clip"]
                duration = (float(nx["vowel_s"]) - float(a["anchor_s"])) * 1000
                following = nx["v"]
            else:
                wav, (start, fixed, cut, pre, ov) = items[solo]
                duration = pre
                prev = label(k, -2 if kind == "CV" else -1)
                if (
                    prev
                    and prev["clip"] == a["clip"]
                    and a["before"] == prev["v"]
                    and abs(float(prev["end_s"]) * 1000 - start) < 0.1
                    and prev["effective_start_s"]
                    and float(prev["effective_end_s"]) * 1000 >= start - 15
                    and not {"gap_before", "geminate"} & set(a["flags"].split("|"))
                ):
                    pad = min(
                        36 if kind == "CV" else 44,
                        start - float(prev["effective_start_s"]) * 1000 - 8,
                    )
                    if pad < 15:
                        pad = 0
                if pad:
                    fi = min(
                        0.85 * (pre + pad),
                        pad + 3 if kind == "CV" else 21 if a["key"] == "N" else 32,
                    )
                    assert start - pad >= 0 and 0 < fi <= pre + pad
                    oto.append(
                        f"{wav}=L-{raw},{start - pad:.3f},{fixed + pad:.3f},{cut - pad:.3f},{pre + pad:.3f},{fi:.3f}"
                    )
                # No extra source audio when left context differs. Do not fade away a plosive.
                if kind == "CV":
                    fi = min(
                        0.6 * pre,
                        6
                        if a["style"] == "gap"
                        or a["consonant"] in ("k", "t", "p", "ch", "ts")
                        else 14,
                    )
                    oto.append(
                        f"{wav}=F-{raw},{start:.3f},{fixed:.3f},{cut:.3f},{pre:.3f},{fi:.3f}"
                    )
            out.write(line.rstrip("\n") + f"\t{pad:.4f}\t{duration:.4f}\t{following}\n")
    assert len({line.split("=")[1].split(",")[0] for line in oto}) == len(oto)
    (bank / "oto.ini").write_text("\n".join(oto) + "\n")

    U = {
        r["alias"]: r
        for r in csv.DictReader((bank / "units.tsv").open(), delimiter="\t")
    }
    lines = (bank / "oto.ini").read_text().splitlines()
    for mode in ["quiet", "relative"]:
        for i, line in enumerate(lines):
            wav, other = line.split("=")
            k, *values = other.split(",")
            if not k.startswith("S-CV-"):
                continue
            r = u[k[2:]]
            if r["style"] != "gap":
                continue
            off, fix, cut, pre, ov = map(float, values)
            rel = float(r["release_s"]) * 1000
            sr, x = wavfile.read(bank / wav, mmap=True)

            def level(t, width=10):
                start = round(t * 44.1)
                return 10 * np.log10(
                    np.mean(
                        (x[start : start + round(width * 44.1)].astype(float) / 32768)
                        ** 2
                    )
                    + 1e-12
                )

            head = level(off)
            if mode == "quiet":
                if (
                    r["consonant"] not in ["p", "t", "k", "ts", "ch", "ky", "py"]
                    or rel - off < 25
                    or head < -48
                ):
                    continue
                pos = min(np.arange(rel - 12, max(rel - 35, off) - 0.01, -1), key=level)
                if level(pos) > min(-48, head - 12):
                    continue
                shift = pos - off
            else:
                vdb = level(off + pre + 5, min(32, max(5, float(r["usable_ms"]) * 0.6)))
                if round(head - vdb, 1) <= -25:
                    continue
                shift = next(
                    (
                        dt
                        for dt in range(10, int(round(rel - off, 2)) - 29)
                        if max(level(off + dt + j, 5) for j in (0, 5, 10))
                        <= min(-60, round(head, 2) - 15)
                    ),
                    None,
                )
                if shift is None:
                    continue
            assert 0 <= ov <= pre - shift <= fix - shift < -cut - shift
            lines[i] = (
                f"{wav}={k},{off + shift:.3f},{fix - shift:.3f},{cut + shift:.3f},{pre - shift:.3f},{ov:.3f}"
            )
    oto = {s.split("=")[1].split(",")[0]: s for s in lines}
    records = prepare_links(U, bank, oto)
    extra = []
    for k, z in records.items():
        recipe.clips[z["clip"]]["links"].append(
            dict(
                start=round(z["offset"] * 44.1),
                quiet=z["quiet"],
                gain=10 ** (-z["attenuation"] / 20),
            )
        )
        wav, params = oto["F-" + k].split("=")
        for code in ("X", "D", "M"):
            tail = params[1:]
            if code in "DM":
                tail = tail.rsplit(",", 1)[0] + "," + str(z["overlap"])
            extra.append(("link-" if code in "XM" else "") + wav + "=" + code + tail)

    lines += extra
    O = {}
    for line in lines:
        wav, other = line.split("=")
        k, *params = other.split(",")
        O[k] = (wav, list(map(float, params)))
    assert len(O) == len(lines)
    extras = []

    def add(k, wav, params):
        off, fix, cut, pre, ov = params
        assert (
            k not in O
            and min(off, ov) >= 0
            and ov <= pre + 0.001
            and pre <= fix + 0.001
            and fix < -cut
        ), (k, params)
        O[k] = (wav, params)
        extras.append(wav + "=" + k + "," + ",".join(f"{v:.3f}" for v in params))

    def sound(f):
        sr, x = wavfile.read(bank / f, mmap=True)
        assert sr == 44100 and x.dtype == np.int16
        return x

    def idx(ms):
        return round(ms * 44.1)

    def air():
        # Only attenuate the low, periodic component before the frication. Leave the hiss intact.
        sos = butter(4, 1850, fs=44100, output="sos")
        recipe.sos = sos
        for k in list(air_keys(bank, O, u)):
            f, (off, fix, cut, pre, ov) = O[k]
            x = sound(f)
            i = idx(off)
            end = idx(off - cut)
            # Preserve 20 ms of context at each side.
            start = max(0, i - 882)
            y = x[start : end + 882].astype(float)
            limit = idx(min(40, pre - 30))
            low = sosfiltfilt(sos, y)
            t = np.arange(len(y)) - (i - start)
            w = (
                1 + np.cos(np.pi * np.clip((t - limit * 0.45) / (limit * 0.55), 0, 1))
            ) * 0.5
            y -= 0.88 * w * low
            name = "air-" + k + ".wav"
            recipe.clips[f[:-4]]["air"].append(
                dict(name=name, first=start, last=end + 882, at=i, limit=limit)
            )
            wavfile.write(
                bank / name, 44100, np.clip(np.rint(y), -32768, 32767).astype(np.int16)
            )
            add("A-" + k, name, [off - start / 44.1, fix, cut, pre, ov])

    def variants():
        fric = {"s", "sh", "h", "f", "z", "j", "hy"}
        nasal = {"m", "n", "my", "ny", "y", "w"}
        trim = {x["unit"] for x in load("trims.csv")}
        for alias, u in U.items():
            if alias.startswith("VC-"):
                continue
            c = u["key"][:-1]
            n = N[alias.split("-", 1)[1]]
            onset = "F-" + alias if c else alias
            f, (off, fix, cut, pre, ov) = O[onset]
            y = sound(f)
            # Two abbreviated attacks. Never cross the plosive release. Retain transients on taps.
            for prefix, cap in [("Q-", 51), ("T-", 28)]:
                delta = 0.0
                if u["style"] == "gap" and c in ("p", "t", "k", "ky", "ts", "ch"):
                    rel = float(u["release_s"]) * 1000 - off
                    mx = min(pre - cap, rel - (16 if prefix == "Q-" else 10))
                    if mx >= 6:
                        for sh in np.arange(mx, 5, -1):
                            part = y[idx(off + sh) : idx(off + sh) + 220].astype(float)
                            if np.mean(part**2) < (32768 * 0.005) ** 2:
                                delta = sh
                                break
                elif c in fric or c in nasal:
                    # Trim a limited fraction of long, continuous consonants, never the whole onset.
                    delta = max(
                        0, min(pre - cap, pre * (0.20 if prefix == "Q-" else 0.34))
                    )
                if delta >= 4 or (c and pre > cap and ov > 4):
                    add(
                        prefix + alias,
                        f,
                        [
                            off + delta,
                            fix - delta,
                            cut + delta,
                            pre - delta,
                            min(ov, 0.10 * (pre - delta), 6 if prefix == "Q-" else 4),
                        ],
                    )
            fade = (
                6
                if c in ("r", "ry")
                else 23
                if c in fric
                else 29
                if c in nasal
                else 34
                if not c
                else 0
            )
            if fade and abs(ov - min(fade, 0.48 * pre)) >= 3:
                add("C-" + alias, f, [off, fix, cut, pre, min(fade, 0.48 * pre)])
            if (
                alias in trim
                or not n["tail_end_s"]
                or not n["tail_start_s"]
                or "ending" not in n["flags"]
            ):
                continue
            # Use only tails from the same recorded syllable, without passing its annotated end.
            for name in dict.fromkeys(
                [alias, u["solo"], onset, "L-" + alias, "A-" + u["solo"]]
            ):
                if name not in O:
                    continue
                wav, (start, fixed, neg, lead, over) = O[name]
                if wav != f:
                    continue
                spare = min(float(n["tail_end_s"]) * 1000, len(y) / 44.1) - start + neg
                if spare < 18:
                    continue
                for prefix, limit in [("E-", 55), ("B-", 120)]:
                    if prefix == "B-" and spare < 65:
                        continue
                    add(
                        prefix + name,
                        wav,
                        [start, fixed, neg - min(limit, spare), lead, over],
                    )

    def generated():
        # Join the onset of an i-row CV with a short y transition and its target vowel.
        # Match donor pitch and align polarity/phase via signed local correlation.
        for key in "gya nya nyo hyu mya myo rya pya pyo".split():

            def group(k):
                return [
                    v
                    for v in U.values()
                    if v["key"] == k
                    and float(v["usable_ms"]) >= 60
                    and "late_core" not in v["flags"]
                ]

            left = group(key[0] + "i")
            right = group("y" + key[-1])
            combos = []
            for l in left:
                for r in right:
                    diff = abs(float(l["midi"]) - float(r["midi"]))
                    if diff > 2.5:
                        continue
                    penalty = (
                        diff
                        + 0.15 * abs(float(r["midi"]) - 65)
                        + max(0, 180 - float(r["usable_ms"])) / 80
                    )
                    if r["before"] != "i":
                        penalty += 0.7
                    combos.append((penalty, l, r))
            if not combos:
                print("No matching pair:", key)
                continue
            # Selected by audition among the nearest pitch pairs.
            chosen = {
                "rya": "CV-15-0163",
                "pya": "CV-18-0119",
                "gya": "CV-25-0341",
            }.get(key)
            if chosen and any(pair[1]["alias"] == chosen for pair in combos):
                combos = [pair for pair in combos if pair[1]["alias"] == chosen]
            _, l, r = min(combos, key=lambda a: a[0])
            f, (off, _, _, pre, _) = O[l["solo"]]
            a = sound(f)
            i = idx(off)
            mid = idx(off + pre)
            g, (start, _, cut, lead, _) = O[r["solo"]]
            b = sound(g)
            v = idx(start + lead)
            end = idx(start - cut)
            j = max(idx(start), v - idx(42))
            width = idx(15)
            left_tail = a[mid : mid + width].astype(float)

            def match(k):
                q = b[k : k + width].astype(float)
                return np.dot(left_tail, q) / (
                    np.linalg.norm(left_tail) * np.linalg.norm(q) + 1
                )

            j = max(range(j, j + idx(8)), key=match)
            x = a[i : mid + width].astype(float)
            y = b[j:end].astype(float)
            ratio = np.clip(
                np.linalg.norm(left_tail) / (np.linalg.norm(y[:width]) + 1), 0.55, 1.8
            )
            y *= ratio
            mix = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, width))
            pcm = np.r_[x[:-width], left_tail * (1 - mix) + y[:width] * mix, y[width:]]
            scale = min(1, 31500 / (np.max(abs(pcm)) + 1))
            pcm *= scale
            name = "join-" + key + ".wav"
            recipe.joins.append(
                dict(
                    name=name,
                    left=f,
                    right=g,
                    start=i,
                    mid=mid,
                    second=j,
                    end=end,
                    width=width,
                    ratio=ratio,
                    scale=scale,
                )
            )
            anchor = (mid - i + v - j) / 44.1
            wavfile.write(bank / name, 44100, np.int16(np.r_[pcm, np.zeros(882)]))
            add(
                "J-" + key,
                name,
                [0, anchor + 5, -len(pcm) / 44.1, anchor, min(12, 0.35 * anchor)],
            )
        # Preserve the two reviewed post-geminate pyu and one che as manual context takes.
        for id in ("17-0064", "17-0403", "08-0158"):
            n = N[id]
            off = float(n["attack_s"]) * 1000
            pre = float(n["vowel_s"]) * 1000 - off
            if not n["stretch_end_s"]:
                continue
            add(
                "K-" + id,
                n["clip"] + ".wav",
                [
                    off,
                    pre + 5,
                    off - float(n["stretch_end_s"]) * 1000,
                    pre,
                    min(4, pre * 0.4),
                ],
            )

    def strengths():
        # Robust local loudness/brightness relative to the same vowel in the same register.
        bins = defaultdict(list)
        for k, v in U.items():
            if k.startswith("VC-"):
                continue
            n = N[k.split("-", 1)[1]]
            if n["stable_dbfs"] and n["high_band_db"]:
                bins[v["key"][-1]].append(
                    (
                        k,
                        float(v["midi"]),
                        float(n["stable_dbfs"]),
                        float(n["high_band_db"]),
                    )
                )
        result = {}
        for group in bins.values():
            arr = np.array([v[1:] for v in group])
            for k, pitch, db, hf in group:
                subset = arr[abs(arr[:, 0] - pitch) <= 2, 1:]
                if len(subset) < 12:
                    subset = arr[:, 1:]
                delta = np.array([db, hf]) - np.median(subset, axis=0)
                result[k] = round(
                    float(np.clip(0.7 * delta[0] / 7 + 0.3 * delta[1] / 9, -1, 1)), 4
                )
        return result

    air()
    variants()
    generated()
    strength = strengths()
    (bank / "oto.ini").write_text("\n".join(lines + extras) + "\n", newline="\n")
    (bank / "variants.txt").write_text("\n".join(O) + "\n", newline="\n")
    with (bank / "units.tsv").open("w", newline="\n") as out:
        out.write(
            "\t".join(next(iter(U.values())))
            + "\tsoft_link\ttail_bands\tlead_bands\tstrength\n"
        )
        for key, row in U.items():
            f, (off, fix, cut, pre, ov) = O[key]
            tail = spectrum(
                sound(f), off if key.startswith("VC-") else off - cut - 30, 1323
            )
            lead = ""
            if "L-" + key in O:
                lead = spectrum(
                    sound(f), O["L-" + key][1][0], min(1323, idx(float(row["lead_ms"])))
                )
            out.write(
                "\t".join(
                    [
                        *row.values(),
                        str(int(key in records)),
                        tail,
                        lead,
                        str(strength.get(key, 0)),
                    ]
                )
                + "\n"
            )
    print(len(U), "units", len(O), "aliases", len(recipe.joins), "joined sounds")


def spectrum(pcm, t, n):
    from analysis import SMOOTH

    i = round(t * 44.1)
    x = pcm[i : i + n] / 32768.0
    power = abs(np.fft.rfft(np.hanning(len(x)) * x, n=4410)) ** 2
    energy = power[10:610].reshape(24, 25).sum(1)
    return ",".join(
        f"{v:.6f}" for v in np.sqrt(energy @ SMOOTH / (energy.sum() + 1e-15))
    )


def air_keys(bank, O, u):
    def band(t):
        i = round(t * 44.1)
        w = x[i : i + 882].astype(float) / 32768
        if len(w) != 882:
            return -120, -120, 0
        s = np.abs(np.fft.rfft(w * np.hanning(882))) ** 2
        corr = np.correlate(w, w, "full")[881:]
        return (
            10 * np.log10(np.mean(w * w) + 1e-12),
            10 * np.log10((s[70:220].sum() + 1e-18) / (s.sum() + 1e-18)),
            max(corr[70:245] / (corr[0] + 1e-12)),
        )

    for k, (file, (off, _, _, pre, _)) in O.items():
        if (
            not k.startswith("S-CV-")
            or u[k[2:]]["consonant"] not in ("s", "sh", "f", "h")
            or pre < 65
        ):
            continue
        sr, x = wavfile.read(bank / file, mmap=True)
        head = band(off)
        mid = max(
            (band(off + j) for j in range(20, int(pre) - 19, 5)), key=lambda x: x[1]
        )
        if head[2] > 0.50 and head[1] < -14 and mid[1] - head[1] > 10:
            yield k


def plan(x, start, anchor, release):
    # Times here are ms on the donor clip. Source time is untouched.
    def level(t, n=10):
        i = round(t * 44.1)
        return 10 * np.log10(
            np.mean((x[i : i + round(n * 44.1)].astype(float) / 32768) ** 2) + 1e-12
        )

    head = level(start)
    rel = head - level(anchor + 5, 25)
    if rel < -18:
        return
    for k in range(10, min(36, int(release - start) - 24)):
        if level(start + k) > min(-50, head - 15):
            continue
        return dict(
            offset=start,
            head=round(head, 2),
            relative=round(rel, 2),
            quiet=k,
            guard=round(release - start - k - 10, 3),
            attenuation=round(np.clip(22 + rel, 7, 18), 2),
            overlap=min(24, k + 4),
        )


def process(x, z):
    i = round(z["offset"] * 44.1)
    j = i + round((z["quiet"] + 10) * 44.1)
    t = np.arange(j - i) / 44.1
    mix = 0.5 + 0.5 * np.cos(np.pi * np.clip((t - z["quiet"]) / 10, 0, 1))
    gain = 1 - (1 - 10 ** (-z["attenuation"] / 20)) * mix
    return i, j, np.rint(x[i:j] * gain).astype(np.int16)


def prepare_links(units, src, oto):
    byclip = defaultdict(list)
    for k, u in units.items():
        if (
            k.startswith("CV-")
            and u["style"] == "gap"
            and u["key"][:-1] in {"k", "t", "ky", "ts", "ch", "p", "py"}
            and u["before"] in ("a", "i", "u", "e", "o", "N")
        ):
            byclip[u["clip"]].append(k)
    folder = src
    folder.mkdir(exist_ok=True)
    records = []
    for clip, keys in byclip.items():
        sr, x = wavfile.read(src / (clip + ".wav"))
        assert sr == 44100 and x.dtype == np.int16 and x.ndim == 1
        y = x.copy()
        spans = []
        for k in keys:
            off, fix, cut, pre, ov = map(float, oto["F-" + k].split(",")[1:])
            z = plan(x, off, off + pre, float(units[k]["release_s"]) * 1000)
            if not z:
                continue
            i, j, bits = process(x, z)
            assert z["guard"] >= 15 - 1e-3 and z["overlap"] < pre
            spans.append((i, j, round((off - cut) * 44.1)))
            y[i:j] = bits
            records.append(dict(alias=k, clip=clip, **z))
        if spans:
            spans.sort()
            assert all(e <= i + 1 for (_, _, e), (i, _, _) in zip(spans, spans[1:])), (
                clip
            )
            wavfile.write(folder / ("link-" + clip + ".wav"), sr, y)

    return {z["alias"]: z for z in records}
