"""Local synthetic speech and matched noise. Sequential use in one process."""
import ctypes as c
from pathlib import Path
import math
import numpy as np
from scipy.signal import butter, sosfilt, resample_poly
import espeakng_loader

RATE = 16000
VOICES = (("en-us", 154), ("en", 178))
NOISE = (None, 12, 3)
_CALLBACK = c.CFUNCTYPE(c.c_int, c.POINTER(c.c_short), c.c_int, c.c_void_p)


class Speaker:
    """Use the eSpeak NG synchronous callback. No audio device or user input."""
    def __init__(self):
        self.engine = c.CDLL(espeakng_loader.get_library_path())
        def fn(name, result, *args):
            call = getattr(self.engine, "espeak_" + name)
            call.restype, call.argtypes = result, list(args)
            return call
        i, s, p = c.c_int, c.c_char_p, c.c_void_p
        folder = Path(espeakng_loader.get_data_path()).parent
        self.hz = fn("Initialize", i, i, i, s, i)(2, 0, str(folder).encode(), 0x8000)
        if self.hz <= 0:
            raise RuntimeError("eSpeak initialization failed")
        self.version = fn("Info", s, p)(None).decode()
        self.set_voice = fn("SetVoiceByName", i, s)
        self.param = fn("SetParameter", i, i, i, i)
        self.synth = fn("Synth", i, s, c.c_size_t, c.c_uint, i, c.c_uint, c.c_uint, p, p)
        self.samples = []
        self.collect = _CALLBACK(self._collect)
        fn("SetSynthCallback", None, _CALLBACK)(self.collect)

    def _collect(self, data, n, _):
        if data and n > 0:
            self.samples.append(c.string_at(data, 2 * n))
        return 0

    def render(self, sentence, voice):
        name, pace = voice
        if voice not in VOICES or not sentence or len(sentence) > 180:
            raise ValueError("Use the fixture voices and short prompts")
        self.samples.clear()
        b = sentence.encode("utf-8")
        if self.set_voice(name.encode()) or self.param(1, pace, 0):
            raise RuntimeError("Voice setup failed")
        if self.synth(b, len(b) + 1, 0, 1, 0, 1, None, None) or not self.samples:
            raise RuntimeError("No synthesis output")
        x = np.frombuffer(b"".join(self.samples), dtype="<i2").astype(np.float64)
        scale = math.gcd(self.hz, RATE)
        x = resample_poly(x, RATE // scale, self.hz // scale)
        if np.max(np.abs(x)) == 0:
            raise ValueError("Silent fixture")
        return x / np.max(np.abs(x)) * 0.70


def rms(x):
    return float(np.sqrt(np.mean(np.square(x, dtype=float))))


def perturb(x, snr, seed):
    """Mix low motor tones and filtered broadband hiss. SNR over the full clip."""
    if x.ndim != 1 or not len(x) or not np.isfinite(x).all() or rms(x) <= 0:
        raise ValueError("Expected a non-silent, finite, mono clip")
    if snr is None:
        return x.astype(np.float32), 1.0
    rng = np.random.default_rng(seed)
    t = np.arange(len(x)) / RATE
    hiss = sosfilt(butter(3, [220, 5200], fs=RATE, btype="bandpass", output="sos"),
                   rng.normal(size=len(x)))
    y = hiss + 0.38 * np.sin(2 * np.pi * 98 * t) + 0.18 * np.sin(2 * np.pi * 196 * t)
    mix = x + y * (rms(x) / (rms(y) * 10 ** (snr / 20)))
    gain = min(1.0, 0.98 / np.max(np.abs(mix)))
    return (mix * gain).astype(np.float32), float(gain)
