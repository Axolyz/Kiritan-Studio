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
    """Continuity test for CV and VC, independent of the sustain energy gate."""
    return (y[:, 0] > 0) & (y[:, 1] >= 0.5) & (y[:, 2] > 1e-10)


class Frames:
    def __init__(self, y):
        self.y = y
        # Keep sample-clock arithmetic at boundary ties (e.g. 35 ms).
        self.times = (np.arange(len(y)) * 160 + 80) / 16000
        self.threshold = (
            max(1e-10, float(np.percentile(y[:, 2], 85)) * 0.0064) if len(y) else 1e-10
        )
        self.voiced = reliable(y) & (y[:, 2] > self.threshold)

    def voiced_run(self, a, b):
        """Split at every sustained 6 dB edge, keeping at least three frames."""
        i, j = np.searchsorted(self.times, [a, b])
        bounds = (
            np.flatnonzero(np.diff(np.r_[False, self.voiced[i:j], False])).reshape(
                -1, 2
            )
            + i
        )
        best = None
        for start, stop in bounds:
            power = self.y[start:stop, 2]
            cuts = []
            if len(power) >= 10:
                m = np.median(
                    np.lib.stride_tricks.sliding_window_view(power, 5), axis=1
                )
                peaks = np.maximum(m[5:], m[:-5])
                floors = np.minimum(m[5:], m[:-5])
                cuts = (start + 5 + np.flatnonzero(peaks > floors * 10**0.6)).tolist()
            for l, r in zip([start] + cuts, cuts + [stop]):
                if r - l < 3:
                    continue
                left = max(a, float(self.times[l]) - 0.005)
                right = min(b, float(self.times[r - 1]) + 0.005)
                duration = right - left
                if best is None or duration > best[0] + 1e-9:
                    best = (duration, left, right)
        if best is not None:
            return dict(start=best[1], end=best[2])

    def pitch(self, a, b):
        first = self.times.searchsorted(a)
        end = self.times.searchsorted(b, side="right")
        y = self.y[first:end]
        hz = y[(y[:, 0] > 0) & (y[:, 1] >= 0.5), 0]
        if len(hz) < 3 or 2 * len(hz) < len(y):
            return None, None
        low, mid, high = np.percentile(69 + 12 * np.log2(hz / 440), [10, 50, 90])
        return float(mid), float((high - low) * 100)
