"""Matched offline ASR experiment. Read README for scope and interpretation."""
import os
os.environ["HF_HUB_OFFLINE"] = "1"
import argparse
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import platform
import time
import numpy as np
from scipy.io.wavfile import write

from cases import CASES
from menu import MENUS, context
from score import score, totals
from speech import Speaker, VOICES, NOISE, RATE, perturb

REVISION = "0d3d19a32d3338f10357c0889762bd8d64bbdeba"
def checksum_index():
    manifest = Path(__file__).with_name("model.sha256").read_text(encoding="ascii")
    files = {name: digest for digest, name in (line.split() for line in manifest.splitlines())}
    if set(files) != {"config.json", "model.bin", "tokenizer.json", "vocabulary.txt"}:
        raise ValueError("Unexpected model manifest")
    return files


FILES = checksum_index()
MODES = ("plain", "catalog")


def verify(folder):
    for filename, expected in FILES.items():
        with (folder / filename).open("rb") as fd:
            if hashlib.file_digest(fd, "sha256").hexdigest() != expected:
                raise ValueError("Unexpected file hash for " + filename)


def decode(model, x, prior):
    started = time.perf_counter()
    segments, _ = model.transcribe(x, language="en", temperature=0.0, beam_size=1,
                                  initial_prompt=prior, vad_filter=False,
                                  condition_on_previous_text=False)
    text = " ".join(s.text.strip() for s in segments)
    return text, round((time.perf_counter() - started) * 1000, 3)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("model", type=Path, help="Verified tiny.en CTranslate2 model directory")
    parser.add_argument("--audio", action="store_true", help="Write only local, synthetic WAVs")
    args = parser.parse_args()
    verify(args.model)
    from faster_whisper import WhisperModel
    speaker = Speaker()
    engine = WhisperModel(str(args.model.resolve()), device="cpu", compute_type="int8",
                          cpu_threads=3, num_workers=1, local_files_only=True)
    if not engine.model.compute_type.startswith("int8"):
        raise ValueError("Use an INT8-capable CPU for this exercise")
    out = Path("local")
    out.mkdir(exist_ok=True)
    if args.audio:
        (out / "audio").mkdir(exist_ok=True)
    warm = speaker.render("Welcome to the cafe.", VOICES[0])
    for prompt in (None, context(MENUS["harbor"])):
        decode(engine, warm.astype(np.float32), prompt)
    rows = []
    for i, case in enumerate(CASES, 1):
        for j, voice in enumerate(VOICES):
            clean = speaker.render(case.text, voice)
            for m, snr in enumerate(NOISE):
                key = f"{i:02}-{j}-{m}"
                seed = i * 100 + j
                x, gain = perturb(clean, snr, seed)
                if args.audio:
                    write(out / "audio" / (key + ".wav"), RATE, x)
                for mode in MODES[::(-1 if (i+j+m) % 2 else 1)]:
                    prompt = context(MENUS[case.site]) if mode == "catalog" else None
                    heard, ms = decode(engine, x, prompt)
                    rows.append(dict(pair=key, case=i, site=case.site, version=case.revision,
                                     group=case.group, expected=case.expected, reference=case.text,
                                     voice=voice[0], pace=voice[1], snr=snr, seed=seed,
                                     samples=len(x), gain=round(gain, 6), mode=mode,
                                     pcm=hashlib.sha256(x.tobytes()).hexdigest(),
                                     ms=ms, heard=heard, **score(case, heard)))
        print(f"Case {i:02}/{len(CASES)}, {len(rows)} decodes", flush=True)
    report = dict(metadata={
        "revision": REVISION, "model": "Systran/faster-whisper-tiny.en",
        "runtime": platform.python_version(), "system": platform.system(),
        "machine": platform.machine(), "compute_type": engine.model.compute_type,
        "threads": 3, "espeak": speaker.version, "sample_rate": RATE,
        "dependencies": {k: version(k) for k in ("espeakng-loader", "numpy", "scipy",
                         "ctranslate2", "faster-whisper", "tokenizers")},
        "prompts": {k: context(v) for k, v in MENUS.items()}}, rows=rows)
    temp = out / "run.tmp"
    temp.write_text(json.dumps(report, ensure_ascii=True, separators=(",", ":")) + "\n", "utf-8")
    temp.replace(out / "run.json")
    for m in MODES:
        data = [r for r in rows if r["mode"] == m]
        print(m, totals(data), "p50/p95 ms", np.percentile([r["ms"] for r in data],[50,95]))


if __name__ == "__main__":
    main()
