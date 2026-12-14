# Demo video script

> **Generated video:** `demo/out/auditgraph-demo.mp4` (1080p), with captions in `demo/out/auditgraph-demo.srt`.
> **Flow, step by step:** landing page (problem, how it works, benchmark proof) → the app opens on the shared,
> read-only demo workspace → *My workspace* creates a private workspace → **step 1, upload evidence**: the eight
> fictional Meridian files are uploaded one by one on Data Sources (a CSV register, then the 2024 annual report, then
> the other six in date order) and the processing stages are shown → the wait for processing is cut, and an on-screen
> note says how long it really took → the new workspace's overview, Graph Explorer, path discovery and Timeline →
> **step 2, the AI Investigator** answers with citations → **step 3, a case**: an investigation with the entities under
> review and its PDF report → the Benchmarks page → back to the landing page.
> `make demo-video` rebuilds it: `demo/build.py script` writes the narration (benchmark figures from the API; the facts
> it states about the fictional files are checked against a graph that holds them), Piper voices it, Playwright records
> the app in time with it (`demo/record.cjs`), `build.py verify` checks that the workspace created on camera supports
> every fact the narrator states, and ffmpeg cuts the processing wait and adds burned-in captions, voice and ducked music.
> **Voice:** synthetic placeholder: Piper TTS, voice `en_GB-northern_english_male-medium`, trained on OpenSLR SLR83
> (CC BY-SA 4.0; credit this in the video description). No Nigerian-accented synthetic voice was available offline, so
> a Nigerian/West African male voiceover can still be recorded by a person: record each line of
> `demo/out/segments.json`, save it as `demo/out/voice/<id>.wav`, then run `build.py tts --durations-only`,
> `record.cjs`, `build.py verify` and `build.py assemble`.
> **Music:** original, synthesized by `demo/build.py music` (no third-party audio).
> The table below is the earlier storyboard, kept for a human-edited cut; the generated video follows `demo/out/segments.json`.

**Voice:** recorded by a person: a Nigerian / West African male narrator, calm and confident, natural accent, unhurried
(about 140 words per minute). It has not been recorded yet. See "Recording guide" below.
**Captions:** burn in the caption lines below (they match the narration, shortened for reading). The same lines, with
timings, are in `docs/demo_captions.srt` for the video editor; adjust the timings to the final recording.
**Data:** the Meridian / Halden / Greyline companies are synthetic and fictional. Keep the "Synthetic demo data"
banner visible. Benchmark figures are on screen only on the Benchmarks page and come from the committed result files.

| Time | Screen | Narration | Caption |
|---|---|---|---|
| 0:00–0:12 | Overview page | "Risk in a company rarely sits in one document. It hides in the connections between them. This is AuditGraph." | Risk hides in the connections. |
| 0:12–0:30 | Data Sources: drop a PDF, watch the stage stepper | "I upload a filing. SelfGraph reads it and turns it into entities and relationships, each with its source sentence and its date, and stores them in HydraDB." | SelfGraph → HydraDB, with evidence and dates |
| 0:30–0:50 | Graph Explorer, focus Meridian Holdings, 2 hops | "Here is the graph: who owns whom, who sits on which board, which money moved where. Every edge links back to its source." | Every edge has a source |
| 0:50–1:10 | Graph Explorer: as-of date slider, then Timeline compare | "Now time travel. On the 2024 date Greyline holds 22 percent. The 2025 report restates it as 9 percent. AuditGraph keeps both and flags the change." | Time travel: 22% → 9% restated |
| 1:10–1:35 | Investigations / risk list | "Seven risk rules run on the graph itself: shared directors, circular transactions, restated stakes, possible related parties." | 7 graph risk rules, no guesswork |
| 1:35–2:10 | AI Investigator: ask "How is Meridian connected to Bastion Capital?" | "I ask in plain English. The investigator finds real paths in HydraDB and answers only from that evidence. Each claim cites a fact and a source. If it cannot prove something, it says so." | Answers cite graph paths and sources |
| 2:10–2:40 | Benchmarks page | "Does the graph actually help? On FinanceBench, 150 questions over real SEC filings, with the same text, embedder and model, graph retrieval finds the gold evidence pages 65 percent of the time against 26 for vector RAG." | FinanceBench: 65% vs 26% evidence recall |
| 2:40–2:55 | Reports: download PDF | "And the findings export as a report your compliance team can file." | One-click evidence report |
| 2:55–3:05 | Logo + tagline | "AuditGraph. Connect the facts. Uncover the risks." | Connect the facts. Uncover the risks. |

After the full LLM run, add one line to the 2:10 segment with the answer-accuracy result from `BENCHMARK_RESULTS.md`,
whatever it shows.

## Recording guide (for the narrator)

1. **Read the Narration column only**, one row per take. Leave a 2-second pause between rows so the editor can cut
   cleanly. Each row should take roughly as long as its time slot; slower is fine, the screen recording can stretch.
2. **Room:** a small, quiet room with soft furnishings (a wardrobe full of clothes works well). Fans and AC off, phone
   on silent.
3. **Mic:** a USB or lapel mic 15–20 cm from the mouth, slightly off-axis. A recent phone's voice-memo app is
   acceptable if held at the same distance.
4. **Format:** WAV or high-quality M4A, 48 kHz, mono. Record 10 seconds of silence at the start for noise removal.
5. **Pronunciation:** "HydraDB" = *HY-druh dee-bee*; "SelfGraph" = *self graph*; "FinanceBench" = *finance bench*;
   "RAG" = *rag* (one word); "KYB" = *K-Y-B*.
6. **Numbers:** read them exactly as written in the script. If the benchmark segment is updated after the full run,
   record that row again from the updated text.
7. Send the raw takes; editing, captions and music are done afterwards.
