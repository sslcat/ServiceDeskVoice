# Defending the order audit in an interview

## Explain it in a minute

An order can change even when only one word is wrong. “Two” and “one” are equally short, but substituting one for the other changes what a customer receives. This exercise replays identical synthetic audio twice. One run gives a tiny recognition model the active menu for that store. The other runs without the menu. Both transcripts then pass through the same independent set of rules.

I used Codex to implement, run and check this exercise. Before presenting it, reproduce one order yourself, change a rule and explain the result. Claim only the work you can describe. The benchmark uses a local open model. There is no fine-tuning, restaurant deployment or paid voice API.

## Walk one order through the code

1. In `cases.py`, find the third request. It asks for one medium cold brew at Harbor. The expected line is H03/1/medium/standard. The labels are manually defined fixtures.
2. In `speech.py`, find the US English voice at 154 words per minute. The synchronous callback captures 16-bit samples. Resampling changes the sampling grid to 16 kHz. For pair 03-0-1, the noise has one quarter of the speech's approximate RMS amplitude because 10 raised to 12/20 is about four. Reuse the same input for both arms.
3. In `bench.py`, find the two calls to the decoder inside the loop. There is one worker. A menu prompt gives the decoder likely words. Model weights do not change. Consuming the segment iterator inside the timer matters because decoding is lazy.
4. Compare “cold through” with “cold brew”. In `menu.py`, the former cannot resolve to a SKU. The latter resolves at Harbor and the item is active. At Grove, the same item is unavailable. The lookup also checks the menu revision before a proposal.
5. In `score.py`, the edit distance computation holds only the previous and current row. Each cell picks the cheapest substitution, insertion or deletion. Exact actionability separately compares the whole line. A proposal is never charged or sent.
6. In `verify.py`, inspect the expected set of keys, per-input hashes, reference fields, recomputed scores and the cross-run digest. In `report.py` and `report.html`, trace how the third recovered example reaches the read-only browser UI.

## Questions worth practicing aloud

**How well did context work?** Across 96 actionable clips, exact proposals rose from 20 to 38. There were 19 recoveries, one regression, 19 exact in both and 57 misses in both. At +3 dB the prompted version succeeded on only three of 32. Read the [results](README.md) before quoting a number.

**Why keep both metrics?** An extra courtesy word can increase word error without changing intent. Missing “no” can invert a modifier. Word error also counts repetitions, so it can exceed 100%. Compare 11-0-2 against 14-0-2.

**Do the holds prove that the system understood every cancellation?** No. An unintelligible turn also leads to no proposal. Distinguish deliberate cancels from clarifications in a follow-up benchmark. The current metric only tests the action boundary.

**What does the 462 ms p95 mean?** The menu arm has 144 measured, single-worker, offline calls after two warmups across both modes. Sort the times and take the 137th. This excludes network delay and stream endpointing. Do not claim a customer latency advantage from that small difference.

**What makes a fair comparison?** Both modes see the same samples and use the same parser. Their order alternates. Prompts use the full active location menu without labels or request-specific examples. Repeated clips from 24 base scenarios are correlated. Generalization would require held-out catalog families, other voices, realistic acoustics and an approved data collection process.

**What could break in deployment?** A menu may change during a turn. Recheck version and inventory at confirmation, retain a stable request ID, require explicit readback and reconcile uncertain writes before retries. These would be new components. This exercise stops before the write.

## Hands-on practice

- **Inspect a failure.** Select Regressed. Locate the altered word. Write a test showing why applying only the first half of that order would be wrong. Then change the guard locally and run the test.
- **Check the arithmetic.** Manually total 490 and 221 edits over 924 reference words per arm. Subtract the outlier pair from both sides, keeping the original table intact. Explain the change.
- **Prove an invariant.** Change a copy of one row's PCM hash and verify that the audit fails. Restore the data. Then try substituting a mismatched local WAV and run the report.
- **Extend the grammar.** Add a third store with a shared product name, unique SKU, conflicting options and a disabled product. Write one stale revision and one correction case before adding code. Update the fixture counts deliberately and record a new benchmark without overwriting the published evidence.
- **Design a better study.** Reserve an unseen store, vary speaking rate independently and benchmark a two-stage clarification policy. Specify which errors would need human review. Decide before running how much coverage to trade for an extra incorrect item.

## Reference material

[Whisper documentation and limitations](https://github.com/openai/whisper) · [CTranslate2 quantization](https://opennmt.net/CTranslate2/quantization.html) · [Faster Whisper](https://github.com/SYSTRAN/faster-whisper) · [eSpeak NG interface](https://github.com/espeak-ng/espeak-ng/blob/master/src/include/espeak-ng/speak_lib.h) · [Polyphase resampling](https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.resample_poly.html)
