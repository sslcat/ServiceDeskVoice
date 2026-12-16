# Does a menu help speech recognition get the order right?

I wanted to measure an outcome a customer could recognize. Did the system propose the right drink, size, quantity and modifier at the right store? I extended Service Desk Voice with an offline experiment that changes one input to the speech decoder, the menu for the current store.

![Running comparison in Chrome. A plain decode hears cold through while the menu prompt recovers cold brew.](results/order-audit.png)

I used Codex to implement the experiment, test the scoring and build the browser report. All orders and signals are synthetic. This is an independent CPU experiment with Whisper tiny.en. It uses no commercial speech API, restaurant system, real conversation or customer data.

## What happened

The menu recovered 19 exact orders and lost one. Of 96 actionable clips, the system still missed 58 with the menu. I would keep readback and clarification in the interaction.

| Condition | Actionable clips | Exact without menu | Exact with menu | Word error without | Word error with |
|---|---:|---:|---:|---:|---:|
| Clean | 32 | 10 | 22 | 28.6% | 8.4% |
| +12 dB | 32 | 8 | 13 | 38.3% | 20.1% |
| +3 dB | 32 | 2 | 3 | 92.2% | 43.2% |
| All | 96 | 20 | 38 | 53.0% | 23.9% |

Word error uses all 144 clips per mode. Each mode also had 48 clips where no item should be proposed. Both withheld a proposal on all 48. This check only measures the absence of a proposal. An unintelligible transcript can pass it. Neither mode proposed a wrong line on this small set, which gives no assurance of safety in service.

- **03-0-1** illustrates a recovery. A request for cold brew became “cold through” in the plain decode.
- **14-0-2** regressed. The plain transcript preserved the correction from one to two drinks. Menu prompting garbled the change cue and the parser abstained.
- **11-0-2** produced a repetitive plain transcript that accounts for 112 of 490 word edits. The table retains it. As a sensitivity check, removing this pair from both arms changes word error to 41.3% and 23.1%.

## Reproduce it

Start in `examples/order_audit`. Use 64-bit Python 3.12 with an INT8-capable CPU. On Windows I used Python 3.12.15 and uv. A clean environment also avoids test discovery inside unrelated installed packages.

```sh
uv venv --python 3.12 .venv
uv pip install --only-binary :all: -r requirements.txt
uv pip check
```

Activate the environment with `.venv\Scripts\Activate.ps1` in PowerShell or `source .venv/bin/activate` on Linux. To check the published results without downloading model weights, run the following commands.

```sh
python -m unittest -v
python verify.py results/run.json
python report.py
```

Open `local/index.html` in a browser. Select a store, switch from **Recovered** to **Regressed**, and inspect the transcript and proposed item. The saved report has no audio. To hear new synthetic clips, run the following commands from the same directory.

```sh
python fetch.py
python bench.py local/model --audio
python verify.py results/run.json local/run.json
python report.py local/run.json
```

The fetch step downloads about 78 MB from [the pinned public model revision](https://huggingface.co/Systran/faster-whisper-tiny.en/tree/0d3d19a32d3338f10357c0889762bd8d64bbdeba). It verifies each file by SHA-256. The benchmark runs offline and writes only under `local/`. Reload the page and press Play. Omit `--audio` for a first run without WAV files. Use a fresh output folder when changing synthesis settings. If a different CPU or library build changes results, run the verifier separately on each JSON file and inspect the changed pairs before comparing performance.

## Architecture

```mermaid
flowchart LR
    A[24 annotated turns] --> S[eSpeak NG]
    S --> N[16 kHz resampling and seeded noise]
    N --> P[Plain decode]
    N --> M[Menu decode]
    L[Store and revision] --> M
    P --> R[Same rule parser]
    M --> R
    L --> R
    R --> E[Score transcript and item]
    A --> E
    E --> V[Validate paired rows]
    V --> B[Browser comparison]
```

The location selects a fixed inventory prompt with no expected quantities or example order. The parser accepts a single drink and at most one permitted modifier. An explicit correction must contain a complete replacement. A stale revision, unsupported combination or unclear request results in no proposal. Matching is intentionally strict. No code here posts a transaction.

The [reference labels](cases.py) cover 16 valid turns and eight holds. Each appears at two eSpeak voice and speed settings and three sound conditions. The parser is designed for these examples. They are engineering fixtures, not an independent sample of customer behavior. The two voices also differ in pace, so this test cannot separate accent from speed.

## Measurement details

- Windows 11, Intel Core Ultra 5 225U, CPU only, three inference threads, one worker. CTranslate2 4.9.3 reported INT8 weights and float32 computation. Dependencies and actual menu strings are in [the run file](results/run.json).
- [Speech generation](speech.py) resamples from 22,050 Hz to 16 kHz. The noise adds filtered hiss and 98/196 Hz tones. Signal-to-noise ratios use whole-clip RMS including silence. Gain limits peaks after mixing. The two noise levels use the same noise shape within a source case and voice.
- [Inference](bench.py) alternates which mode goes first. Both decode identical samples, greedy beam size one, English, temperature zero, no VAD, no cross-clip context. Two warmups are excluded. Per-decode wall time includes feature processing and consuming the segment generator. It excludes synthesis, downloads, loading, parsing and reporting.
- Median and nearest-rank p95 were 402.5 and 469.0 ms plain, 409.5 and 462.2 ms with the catalog. These are local offline measurements on 308.89 seconds of unique clip input per arm. They cannot predict streaming latency.
- [Word scoring](score.py) divides total token edits by 924 reference words per mode. Case and punctuation are normalized and digits 1 through 3 become words. [Order scoring](menu.py) compares the complete structured line to a manually specified expected value.
- [Validation](verify.py) checks all 144 pairs and recomputes decisions. A second installation reproduced all 288 rows excluding timing. The SHA-256 of the normalized rows was `0f4b1ceb73ddc6294a57181291a24b1fe6b0e30702f9af63bfe459b6d0d24cbc`.

## Dependencies and limits

The repository contains original code, invented text, machine transcripts, an aggregate report and a screenshot. Dependencies install separately. [Faster Whisper](https://github.com/SYSTRAN/faster-whisper), [CTranslate2](https://github.com/OpenNMT/CTranslate2) and [Whisper](https://github.com/openai/whisper) use MIT terms. [NumPy](https://numpy.org/doc/stable/license.html) and [SciPy](https://github.com/scipy/scipy/blob/main/LICENSE.txt) use BSD terms. The [loader](https://github.com/thewh1teagle/espeakng-loader) is separate from [eSpeak NG](https://github.com/espeak-ng/espeak-ng), which has GPL-3.0 and component-specific terms. Review the upstream terms before redistributing a combined runtime. No dependency binaries, audio, voice data or model weights are bundled.

See [the study guide](STUDY.md) for an order trace, failure exercises and questions to practice.
