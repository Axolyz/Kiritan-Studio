"""Offline FCPE adapter for the pinned mel → latent ONNX export, mono 96 kHz input."""

import hashlib
import numpy as np

MODEL_SHA256 = "013b507acd406de122b61ee497300ac6be082511101bc2136b886e48d9737e5d"


def filterbank():
    # Slaney triangular mel filters. Use the same linear and log join at 1 kHz.
    step = np.log(6.4) / 27
    scale = np.linspace(0, 15 + np.log(8) / step, 130)
    edges = np.where(scale < 15, scale * (200 / 3), 1000 * np.exp((scale - 15) * step))
    bins = np.linspace(0, 8000, 513)
    left, mid, right = (edges[i : i + 128, None] for i in range(3))
    triangles = np.minimum((bins - left) / (mid - left), (right - bins) / (right - mid))
    return np.maximum(0, triangles) * (2 / (right - left))


def downsample(pcm):
    # The input/output rate ratio is exactly six, so linear interpolation
    # samples at integral input indices. Drop any incomplete 10 ms frame.
    signal = pcm[::6][: round(len(pcm) / 6)]
    if len(signal) < 433:
        raise ValueError("FCPE needs at least 433 samples at 16 kHz")
    return signal


def energy(signal):
    n = len(signal) // 160
    return np.mean(signal[: n * 160].reshape(n, 160) ** 2, axis=1)


def features(pcm):
    signal = downsample(pcm)
    frames = np.lib.stride_tricks.sliding_window_view(
        np.pad(signal, 432, mode="reflect"), 1024
    )[::160]
    magnitude = np.abs(np.fft.rfft(frames * np.hanning(1024)))
    mel = np.log(np.maximum(magnitude @ filterbank().T, 1e-9)).astype(np.float32)
    return mel, energy(signal)


def decode(latent, power):
    if latent.shape != (len(power), 360) or not np.isfinite(latent).all():
        raise ValueError("Invalid FCPE output")
    bins = np.linspace(1200 * np.log2(3.27), 1200 * np.log2(197.55), 360)
    peak = latent.argmax(axis=1)
    offsets = peak[:, None] + np.arange(-4, 5)
    positions = offsets.clip(0, 359)
    weights = np.take_along_axis(latent, positions, axis=1).astype(float)
    weights[positions != offsets] = 0
    total = weights.sum(axis=1)
    cents = np.divide(
        (weights * bins[positions]).sum(axis=1),
        total,
        out=np.zeros(len(total)),
        where=total != 0,
    )
    return np.column_stack(
        (10 * 2 ** (cents / 1200), latent.max(axis=1), power)
    ).astype(np.float32)


def predictor(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != MODEL_SHA256:
        raise ValueError("FCPE 模型 SHA-256 不符，请核对开发文档中的版本")
    import onnxruntime as ort

    options = ort.SessionOptions()
    options.intra_op_num_threads = 0
    net = ort.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])

    def predict(pcm):
        mel, power = features(pcm)
        latent = net.run(["latent"], {"mel": mel[None]})[0]
        return decode(latent[0], power)

    return predict
