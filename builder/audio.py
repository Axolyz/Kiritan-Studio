"""Read only the selected ranges. Both clocks start at frame zero."""

from pathlib import Path
import csv, wave
import numpy as np
from scipy.io import wavfile
from scipy.signal import resample_poly

HERE = Path(__file__).resolve().parent
SR = 96000


def clips():
    with (HERE / "clips.csv").open(encoding="utf8") as f:
        return list(csv.DictReader(f))


def source_files(directory):
    directory = Path(directory)
    files = {
        p.stem: p
        for p in directory.iterdir()
        if p.is_file() and p.suffix.lower() == ".wav"
    }
    for r in clips():
        key = r["clip"]
        name = key if key in files else key[:2]
        if name not in files:
            raise FileNotFoundError(
                f"缺少 {name}.wav，请选择包含 01.wav 至 50.wav 的文件夹"
            )
        start, end = int(r["start"]), int(r["end"])
        with wave.open(str(files[name]), "rb") as f:
            count = end - start if name == key else int(r["frames"])
            if (
                f.getnchannels(),
                f.getframerate(),
                f.getsampwidth(),
                f.getnframes(),
            ) != (1, SR, 3, count):
                raise ValueError(
                    f"{name}.wav 需要单声道 96 kHz 24 bit 原始录音，长度 {count} 帧"
                )
            if name != key:
                f.setpos(start)
            raw = f.readframes(end - start)
            if len(raw) != 3 * (end - start):
                raise EOFError(name)
            x = np.empty((end - start, 4), np.uint8)
            x[:, 0] = 0
            x[:, 1:] = np.frombuffer(raw, np.uint8).reshape(-1, 3)
            yield r, x.view("<i4").ravel()


def resample(x, path):
    y = resample_poly(x.astype(float) / 65536, 147, 320)
    wavfile.write(path, 44100, np.clip(np.rint(y), -32768, 32767).astype("<i2"))
