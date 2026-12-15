"""Local pitch analysis. 10 ms steps, columns in Hz, confidence, mean square."""

import numpy as np
from scipy.signal import resample_poly


def measure(pcm):
    # Normalized autocorrelation at 12 kHz. Prefer the earliest convincing peak.
    x = resample_poly(pcm, 1, 8)
    n = len(x) // 120
    frames = np.lib.stride_tricks.sliding_window_view(np.pad(x, (180, 180)), 480)[
        ::120
    ][:n]
    blocks = frames - frames.mean(1, keepdims=True)
    corr = np.fft.irfft(abs(np.fft.rfft(blocks, 1024)) ** 2, 1024)[:, :151]
    energy = np.cumsum(np.pad(blocks**2, ((0, 0), (1, 0))), axis=1)
    lag = np.arange(151)
    corr *= 2 / (energy[:, 480 - lag] + energy[:, 480, None] - energy[:, lag] + 1e-12)
    peaks = (corr[:, 1:-1] > corr[:, :-2]) & (corr[:, 1:-1] >= corr[:, 2:])
    peaks[:, :11] = False
    strength = np.where(peaks, corr[:, 1:-1], 0)
    best = strength.max(1)
    i = np.arange(n)
    k = (strength >= np.maximum(0.5, best * 0.92)[:, None]).argmax(1) + 1
    a, b, c = (corr[i, k + d] for d in (-1, 0, 1))
    delta = np.clip(0.5 * (a - c) / np.minimum(a - 2 * b + c, -1e-12), -0.5, 0.5)
    return np.column_stack(
        (
            np.where(best >= 0.5, 12000 / (k + delta), 0),
            best,
            (x[: n * 120].reshape(n, 120) ** 2).mean(1),
        )
    ).astype("f4")


def reliable(y):
    return (
        (y[:, 0] > 0)
        & (y[:, 1] >= 0.5)
        & (y[:, 2] > max(1e-10, np.percentile(y[:, 2], 85) * 0.0064 if len(y) else 0))
    )


class Frames:
    def __init__(self, y):
        self.y = y
        self.times = (np.arange(len(y)) + 0.5) * 0.01
        self.ok = reliable(y)

    def voiced_run(self, a, b):
        i, j = np.searchsorted(self.times, [a, b])
        mask = self.ok[i:j]
        bounds = np.flatnonzero(np.diff(np.r_[False, mask, False])).reshape(-1, 2) + i
        segments = []
        for l, r in bounds:
            p = self.y[l:r, 2]
            if len(p) >= 10:
                m = np.median(np.lib.stride_tricks.sliding_window_view(p, 5), axis=1)
                dif = np.abs(10 * np.log10(m[5:] / m[:-5]))
                jumps = np.flatnonzero(dif > 6)
                groups = np.split(jumps, np.flatnonzero(np.diff(jumps) > 1) + 1)
                cuts = [l + 5 + g[dif[g].argmax()] for g in groups if len(g)]
            else:
                cuts = []
            segments.extend(zip([l] + cuts, cuts + [r]))
        if segments:
            l, r = max(segments, key=lambda t: t[1] - t[0])
            return dict(start=max(a, l * 0.01), end=min(b, r * 0.01))

    def pitch(self, a, b):
        i, j = np.searchsorted(self.times, [a, b])
        hz = self.y[i:j, 0][self.ok[i:j]]
        if not len(hz):
            return None, None
        low, mid, high = np.percentile(69 + 12 * np.log2(hz / 440), [10, 50, 90])
        return float(mid), float((high - low) * 100)
