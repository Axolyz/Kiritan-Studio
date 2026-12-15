"""Build read-only-source CVVC annotations. All internal times are clip seconds."""

import numpy as np
from pitch import Frames, reliable

SR = 96000
V = set("aiueo")
N = V | {"N"}
STOP = set("ktpbdg") | set("ky py gy by ch ts".split())
EDGE = {"br", "pau", ""}


def consonant(p):
    return p not in N | EDGE | {"cl"}


def readlab(p):
    L = [
        (float(a), float(b), ph)
        for a, b, ph in (
            s.split() for s in p.read_text(encoding="utf8").splitlines() if s.strip()
        )
    ]
    assert all(a < b for a, b, _ in L) and all(u[1] == v[0] for u, v in zip(L, L[1:]))
    return L


def spans(mask):
    return np.flatnonzero(np.diff(np.r_[False, mask, False])).reshape(-1, 2)


def ms(t):
    return round(t * 1000, 2)


def db(power):
    return 10 * np.log10(np.maximum(1e-12, power))


# 24 bands spaced 250 Hz apart. Redistribute each band to its neighbours.
BANDS = np.arange(24)
SMOOTH = np.exp(-0.5 * ((BANDS[:, None] - BANDS[None, :]) / 2) ** 2)
SMOOTH /= SMOOTH.sum(axis=1, keepdims=True)


def stretch_bounds(met, a, b, c, pre, post):
    """Envelope-stable, reliable voicing with room for coarticulation."""
    if not met["stable_ms"]:
        return None, None, None
    left = max(
        met["stable_start_s"],
        a + (0.015 if c in ("y", "w", "r", "ry") or pre in N else 0.005),
    )
    right = min(
        met["stable_end_s"], b - (0.015 if post in N | {"r", "y", "w"} else 0.005)
    )
    if right - left < 0.030 - 1e-9:
        return None, None, None
    return left, right, ms(right - left)


class Clip:
    def __init__(self, x, y):
        self.d = len(x) / SR
        self.frames = Frames(y)
        self.times = self.frames.times
        self.ok = reliable(y)
        self.midi = 69 + 12 * np.log2(np.maximum(0.01, y[:, 0]) / 440)
        self.power = y[:, 2]
        self.level = db(np.mean(x[: len(x) // 480 * 480].reshape(-1, 480) ** 2, axis=1))
        self.t5 = (np.arange(len(self.level)) + 0.5) * 0.005
        # 20 ms spectra every 5 ms, antialias by averaging 6 input samples.
        down = x[: len(x) // 6 * 6].reshape(-1, 6).mean(1)
        blocks = np.lib.stride_tricks.sliding_window_view(
            np.pad(down, (120, 200)), 320
        )[::80][: len(self.level)]
        power = np.abs(np.fft.rfft(blocks * np.hanning(320), axis=1)) ** 2
        bands = np.add.reduceat(power[:, 2:122], np.arange(0, 120, 5), axis=1)
        self.spec = np.sqrt(bands / (bands.sum(1, keepdims=True) + 1e-12))
        self.hi = db(power[:, 50:150].sum(1) / (power.sum(1) + 1e-12))

    def color_drift(self, left, right):
        """Robust distance of broad spectral envelopes from the segment centre."""
        i, j = np.searchsorted(self.t5, [left, right])
        # Average power over 30 ms and smooth along frequency. Individual harmonics
        # moving between narrow FFT bins should not count as a change of vowel.
        bands = self.spec[i:j] ** 2
        if len(bands) < 12:
            return None
        windows = np.lib.stride_tricks.sliding_window_view(bands, 6, axis=0)[::3].mean(
            axis=2
        )
        shapes = np.sqrt(windows @ SMOOTH)
        centre = np.median(shapes, axis=0)
        centre /= np.linalg.norm(centre) + 1e-12
        return float(np.percentile(np.linalg.norm(shapes - centre, axis=1), 90))

    def switch(self, a, t, b, kind):
        # Peak spectral or level change with a prior towards the official boundary.
        if kind == "same":
            return t, "same_vowel"
        before = 0.045 if kind == "vv" else 0.025
        after = 0.045 if kind in ("vv", "glide") else 0.020
        j = np.arange(3, len(self.level) - 3)
        j = j[
            (self.t5[j] >= max(a + 0.018, t - before))
            & (self.t5[j] <= min(t + after, b - 0.018))
        ]
        if len(j) < 2:
            return t, "short_context"
        spec = np.linalg.norm(self.spec[j + 3] - self.spec[j - 3], axis=1)
        change = np.abs(self.level[j + 2] - self.level[j - 2])
        s = spec + 0.035 * np.minimum(16, change) - 6 * abs(self.t5[j] - t)
        k = s.argmax()
        if s[k] < 0.34:
            return t, "weak_transition"
        # A fall into a closure is not a new vowel nucleus.
        if kind == "vv" and self.level[j[k] + 2] < self.level[j[k] - 2] - 7:
            return t, "fall_guard"
        if abs(self.t5[j[k]] - t) < 0.005:
            return t, "within_hop"
        return float(self.t5[j[k]]), "spectral"

    def gap(self, a, t):
        # Detect a sustained fall before the oral release, never force a fixed duration.
        l, r = np.searchsorted(self.t5, [max(a, t - 0.235), t - 0.002])
        v = self.level[l:r]
        if len(v) < 5:
            return None
        peak = np.percentile(v, 85)
        if peak < -53:
            return None
        # Require at least 15 ms of low energy, adjacent to the release.
        low = v < min(peak - 13, -38)
        holes = spans(low)
        usable = [(i, j) for i, j in holes if j - i >= 3 and len(v) - j <= 3]
        if not usable:
            return None
        i, j = usable[-1]
        while i > 0 and v[i - 1] < peak - 6:
            i -= 1
        if i < 2 or t - (l + i) * 0.005 < 0.015:
            return None
        return max(a, (l + i) * 0.005)

    def nucleus(self, a, b, ph):
        i, j = np.searchsorted(self.times, [a, b])
        valid = self.ok[i:j]
        runs = spans(valid)
        segment = self.frames.voiced_run(a, b)
        # Keep shape, continuity, and suitability for stretching separate.
        values = dict(
            effective_start_s=None,
            effective_end_s=None,
            continuous_ms=None,
            stable_start_s=None,
            stable_end_s=None,
            stable_ms=None,
            pitch_midi=None,
            spread_cent=None,
            head_midi=None,
            tail_midi=None,
            stable_dbfs=None,
            high_band_db=None,
            reliable_fraction=None,
        )
        flags = []
        if b - a < 0.085:
            flags.append("short")
        if not len(valid):
            return values, flags + ["no_frames"]
        values["reliable_fraction"] = round(float(valid.mean()), 4)
        if valid.mean() < 0.5:
            flags.append("possible_devoicing" if ph in ("i", "u") else "weak_voicing")
        if len(runs):
            u, v = max(runs, key=lambda r: r[1] - r[0])
            left = max(a, (i + u) * 0.01)
            right = min(b, (i + v) * 0.01)
            values.update(
                effective_start_s=left,
                effective_end_s=right,
                continuous_ms=ms(right - left),
            )
            if left - a > 0.035:
                flags.append("late_voicing")
            if b - right > 0.055:
                flags.append("early_drop")
            if sum(q - p >= 3 for p, q in runs) > 1:
                flags.append("broken")
            head = self.midi[i + u : i + min(u + 6, v)]
            tail = self.midi[i + max(u, v - 6) : i + v]
            if len(head) >= 3:
                values.update(
                    head_midi=float(np.median(head)), tail_midi=float(np.median(tail))
                )
        if segment is None:
            return values, flags + ["no_stable"]
        l, r = segment["start"], segment["end"]
        p, spread = self.frames.pitch(l, r)
        if p is None:
            return values, flags + ["no_pitch"]
        sl = slice(*np.searchsorted(self.times, [l, r]))
        hh = self.hi[slice(*np.searchsorted(self.t5, [l, r]))]
        values.update(
            stable_start_s=l,
            stable_end_s=r,
            stable_ms=ms(r - l),
            pitch_midi=p,
            spread_cent=spread,
            stable_dbfs=db(self.power[sl].mean()),
            high_band_db=np.median(hh) if len(hh) else None,
        )
        if spread > 150:
            flags.append("pitch_motion")
        if r - l < 0.055:
            flags.append("small_core")
        if l - a > 0.055:
            flags.append("late_core")
        return values, flags


def analyze(info, L, clip, overrides, trims):
    """Compute shared boundaries before examining individual units."""
    name = info["clip"]
    offset = info["startFrame"] / SR
    local = {
        i: (max(a - offset, 0.0), min(b - offset, clip.d))
        for i, (a, b, p) in enumerate(L)
        if round(a * SR) < info["endFrame"] and round(b * SR) > info["startFrame"]
    }
    starts = {i: a for i, (a, b) in local.items()}

    def ph(i):
        return L[i][2] if 0 <= i < len(L) else ""

    def code(i):
        return f"{name[:2]}-{i + 1:04}"

    changes = {}
    for i, (t, b) in local.items():
        p, c = ph(i - 1), ph(i)
        if c in EDGE or p in EDGE or i - 1 not in local:
            continue
        a = local[i - 1][0]
        s, reason = t, "lab"
        closure = release = None
        if c in STOP:
            release = t
            if p == "cl":
                closure = a
                reason = "explicit_cl"
            elif p in N:
                closure = clip.gap(a, t)
                if closure is not None:
                    s, reason = closure, "energy_gap"
                else:
                    reason = "no_clear_gap"
        elif p in N and c in N:
            s, reason = clip.switch(a, t, b, "same" if p == c else "vv")
        elif c in ("y", "w", "r", "ry") or p in ("y", "w", "r", "ry"):
            s, reason = clip.switch(a, t, b, "glide" if p in ("y", "w") else "tap")
        # A VV transition can be confused with the following drop. Restore the
        # original onset if the new split consumes most of a short vowel.
        prev = changes.get(i - 1)
        if (
            closure is not None
            and p in N
            and prev
            and prev["method"] == "spectral"
            and s - starts[i - 1] < 0.025
            and a < starts[i - 1]
        ):
            starts[i - 1] = a
            prev.update(join_s=a, method="short_guard")
            prev["separation_s"] = None
        if code(i) in overrides:
            s = float(overrides[code(i)])
            if c in STOP:
                closure = s
            reason = "listened"
        if reason == "spectral" and min(s - starts[i - 1], b - s) < 0.018:
            s, reason = t, "narrow_guard"
        if not starts[i - 1] + 0.004 < s < b - 0.004 and s != t:
            s, reason = t, "guarded"
            if c in STOP:
                closure = None
        starts[i] = s
        separation = None
        if p in N and c in N and s - a > 0.065:
            g = clip.gap(a, s)
            if g is not None and s - g >= 0.040:
                separation = g
        changes[i] = dict(
            id=code(i),
            clip=name,
            left=p,
            right=c,
            lab_s=t,
            join_s=s,
            closure_s=closure,
            release_s=release,
            separation_s=separation,
            method=reason,
        )
    rows = []
    for i in local:
        v = ph(i)
        if v not in N:
            continue
        pre, post = ph(i - 1), ph(i + 1)
        c = pre if consonant(pre) else ""
        a, b = starts[i], starts.get(i + 1, local[i][1])
        assert a < b
        split = changes.get(i + 1, {}).get("separation_s")
        if split is not None and split > a + 0.01:
            b = split
        met, flags = clip.nucleus(a, b, v)
        if split is not None:
            flags.append("gap_after")
        if changes.get(i, {}).get("separation_s") is not None:
            flags.append("gap_before")
        lc = changes.get(i - 1, {}) if c else {}
        rc = changes.get(i + 1, {})
        if c in STOP and not lc:
            lc = {"release_s": local[i - 1][0]}
        if c in ("r", "y", "w", "ry") or post in ("r", "y", "w", "ry"):
            flags.append("tap_glide")
        if pre in V and v in V or post in V and v in V:
            flags.append("vv")
        if post == v or pre == v:
            flags.append("repeated")
        if post in STOP and rc.get("closure_s") is None:
            flags.append("check_closure")
        if c and ph(i - 2) == "cl":
            flags.append("geminate")
        if post == "cl":
            flags.append("before_cl")
        if post in EDGE:
            flags.append("ending")
        if c and a - starts[i - 1] < 0.012:
            flags.append("brief_attack")
        if post in ("r", "y", "w", "ry") or post in N:
            if rc.get("method") == "weak_transition":
                flags.append("ambiguous_join")
        # The end of the sustained sound and the end of the natural release are distinct.
        tail_start = tail_end = None
        if post in EDGE:
            tail_end = b
            if met["stable_end_s"] is not None:
                tail_start = met["stable_end_s"]
        # Keep optional phrase-end gestures independent of CV/V availability.
        if tail_start and tail_end - tail_start < 0.005:
            tail_start = None
        stretch_l, stretch_r, stretch_ms = stretch_bounds(met, a, b, c, pre, post)
        if met["stable_ms"] and not stretch_ms:
            flags.append("no_stretch")
        drift = None
        if stretch_ms:
            unit = ("CV-" if c else "V-") + code(i)
            drift = clip.color_drift(stretch_l, min(stretch_r, trims.get(unit, b)))
        if met["continuous_ms"] and met["continuous_ms"] < 55:
            flags.append("brief_voicing")
        rows.append(
            dict(
                id=code(i),
                clip=name,
                lab_line=i + 1,
                cv=c + v,
                c=c,
                v=v,
                before=ph(i - 2) if c else pre,
                after=post,
                clip_offset_frames=info["startFrame"],
                lab_start_s=local[i][0],
                lab_end_s=local[i][1],
                attack_s=starts[i - 1] if c else a,
                closure_s=lc.get("closure_s"),
                release_s=lc.get("release_s"),
                vowel_s=a,
                end_s=b,
                next_release_s=rc.get("release_s"),
                next_closure_s=rc.get("closure_s"),
                tail_start_s=tail_start,
                tail_end_s=tail_end,
                stretch_start_s=stretch_l,
                stretch_end_s=stretch_r,
                stretch_ms=stretch_ms,
                color_drift=drift,
                **met,
                flags="|".join(flags),
            )
        )
    return rows, list(changes.values())
