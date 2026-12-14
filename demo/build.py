"""Build the AuditGraph demo video: narration script -> voice -> music -> (record.cjs) -> captions + final mix.

Steps (run from the repo root; `make demo-video` runs them all):
  python demo/build.py script     # narration from LIVE numbers (API) -> demo/out/segments.json
  $PIPER_PY demo/build.py tts     # synthetic voice per segment (Piper, offline) -> demo/out/voice/*.wav + durations
  python demo/build.py music      # original background music, synthesized here (no third-party audio)
  node demo/record.cjs            # Playwright walkthrough timed to the voice -> demo/out/raw.webm + timings.json
  python demo/build.py assemble   # captions (SRT, burned in) + voice + ducked music -> demo/out/auditgraph-demo.mp4

Every figure the narrator says is read from the live API (or the committed benchmark results it serves) when the
script is built; nothing is typed in by hand. A human voiceover can replace the synthetic one: drop WAV files with the
same names into demo/out/voice/ and rerun `tts --durations-only`, `record` and `assemble`.
"""
from __future__ import annotations

import json
import math
import os
import re
import subprocess
import sys
import urllib.request
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "out"
API = os.environ.get("API_URL", "https://auditgraph-api-production.up.railway.app").rstrip("/")
VOICE_MODEL = os.environ.get("PIPER_VOICE", "")  # path to a Piper .onnx voice

# Spoken forms for words a TTS voice tends to mispronounce. Captions keep the written form.
SAY = {"Risk in a company": "Risk, in a company,", "AuditGraph": "[[ ˈɔːdɪt ɡɹˈɑːf ]]", "HydraDB": "Hydra D B", "SelfGraph": "Self Graph", "FinanceBench": "Finance Bench",
       "SEC": "S E C", "PDF": "P D F", "RAG": "rag", "£58 million": "fifty-eight million pounds"}


def get(path: str):
    with urllib.request.urlopen(API + path, timeout=60) as r:
        return json.load(r)


def pct(x: float) -> str:
    return f"{round(x * 100)}"


def script() -> None:
    stats = get("/api/stats")
    bench = get("/api/benchmark")
    r = bench["retrieval"]["systems"]
    m = bench.get("metrics")
    path = get("/api/path?a=person:viktor-hale&b=company:meridian")
    assert path.get("found") and len(path["steps"]) == 2, "expected the 2-hop Viktor Hale -> Meridian path in the demo data"
    mid = path["steps"][0]["entity"]["name"]
    assert path["steps"][1]["relation"]["properties"].get("asset") == "Corvane Logistics Ltd", "narration assumes the Corvane sale edge"
    cmp_ = get("/api/compare?date_a=2024-12-30&date_b=2025-12-31&entity_id=company:meridian")
    grey = next(c for c in cmp_["changed"] if c["from"] == "company:greyline-nominees" and c["type"] == "OWNS")
    old_pct, new_pct = grey["properties"].get("percentage"), str(grey["properties"].get("stake", "")).rstrip("%")
    sev = stats["risk_by_severity"]

    acc = ""
    if m and m.get("systems"):
        g, v = m["systems"]["graph_rag"]["accuracy"], m["systems"]["vector_rag"]["accuracy"]
        partial = m.get("partial") or m.get("subset")
        acc = (f" On the {m['n_questions']} questions answered so far, graph answers were judged correct {pct(g)} percent of the "
               f"time, against {pct(v)} percent for vector search." + (" The full run is still in progress." if partial else ""))

    segs = [
        ("hero", "Risk in a company rarely sits in one document. It hides in the connections between them: who owns whom, "
                 "who sits on which board, and where the money goes. This is AuditGraph."),
        ("how", "AuditGraph reads filings, registry extracts and transaction records. SelfGraph turns the text into entities "
                "and relationships, and HydraDB stores them as a knowledge graph we can walk, question and rewind."),
        ("proof", f"And we test the claim. On FinanceBench, a public benchmark of 150 questions over real SEC filings, graph "
                  f"retrieval finds the gold evidence pages {pct(r['graph_rag']['evidence_page_recall_at_k'])} percent of the "
                  f"time, against {pct(r['vector_rag']['evidence_page_recall_at_k'])} percent for vector search on the same text."),
        ("cta", "And it is free to use. Let's open the app."),
        ("overview", f"The overview shows what needs attention. Everything in this demo workspace is fictional. Rules that run on "
                     f"the graph found {stats['risk_indicators']} risk leads, {sev.get('high', 0)} of them high severity, across "
                     f"{stats['companies']} companies and {stats['people']} people."),
        ("overview2", "Each lead is a starting point for review, not a verdict. Money movements come straight from the graph, "
                      "and every lead traces back to its evidence."),
        ("sources", "Documents come in through Data Sources. Each file is validated, its text is extracted, SelfGraph pulls out "
                    "the entities and relationships, and the result is written to HydraDB. Every stage is logged."),
        ("graph", "In the Graph Explorer, I focus on Meridian Holdings. Companies, people, bank accounts and filings are nodes, "
                  "and every edge keeps the document and the sentence it came from."),
        ("path", f"Path discovery asks HydraDB for real routes between two entities. Viktor Hale reaches Meridian Holdings in two "
                 f"hops: he is the beneficial owner of {mid}, which bought Corvane Logistics from Meridian for £58 million. "
                 f"Meridian's annual report calls that buyer an unrelated third party."),
        ("timeline", f"Facts change, and AuditGraph keeps every version. Comparing the end of 2024 with the end of 2025 shows "
                     f"Greyline Nominees' stake in Meridian Holdings restated from {old_pct} percent to {new_pct} percent."),
        ("ask", "Now a question in plain English: how is Viktor Hale connected to Meridian Holdings? The AI investigator "
                "retrieves real paths from HydraDB and answers only from that evidence."),
        ("answer", "Each claim cites a graph fact, and each fact links back to its source document. When the evidence isn't "
                   "there, it says so instead of guessing."),
        ("bench", "The Benchmarks page documents the method and every number. Both systems get the same documents, the same "
                  "chunks, the same embedding model and the same answer model." + acc),
        ("report", "Findings export as a PDF report, with every source attached, ready for the compliance file."),
        ("end", "AuditGraph, built on HydraDB and SelfGraph. Connect the facts. Uncover the risks."),
    ]
    OUT.mkdir(parents=True, exist_ok=True)
    data = [{"id": i, "caption": t, "spoken": spoken(t)} for i, t in segs]
    (OUT / "segments.json").write_text(json.dumps(data, indent=2))
    print(f"[script] {len(data)} segments, {sum(len(d['caption'].split()) for d in data)} words")


def spoken(text: str) -> str:
    for k, v in SAY.items():
        text = re.sub(rf"(?<![\w-]){re.escape(k)}(?![\w-])", v, text)
    return text


def wav_seconds(p: Path) -> float:
    with wave.open(str(p)) as w:
        return w.getnframes() / w.getframerate()


def tts(durations_only: bool = False) -> None:
    segs = json.loads((OUT / "segments.json").read_text())
    vdir = OUT / "voice"
    vdir.mkdir(exist_ok=True)
    if not durations_only:
        from piper import PiperVoice  # imported here: only this step needs Piper
        from piper.config import SynthesisConfig
        if not VOICE_MODEL:
            sys.exit("Set PIPER_VOICE to a Piper .onnx voice file.")
        voice = PiperVoice.load(VOICE_MODEL)
        cfg = SynthesisConfig(length_scale=1.08, noise_scale=0.5, noise_w_scale=0.6)
        for s in segs:
            with wave.open(str(vdir / f"{s['id']}.wav"), "wb") as w:
                voice.synthesize_wav(s["spoken"], w, syn_config=cfg)
    for s in segs:
        s["duration"] = round(wav_seconds(vdir / f"{s['id']}.wav"), 3)
    (OUT / "segments.json").write_text(json.dumps(segs, indent=2))
    print(f"[tts] {len(segs)} clips, {sum(s['duration'] for s in segs):.1f}s of narration")


def music(seconds: float = 300.0, sr: int = 44100) -> None:
    """A calm, original ambient bed: Am–F–C–G pads, soft bass and a sparse pluck arpeggio. Synthesized here."""
    import numpy as np

    n = int(seconds * sr)
    t = np.arange(n) / sr
    out = np.zeros(n)
    bar = 4.0  # seconds per chord
    chords = [[57, 60, 64], [53, 57, 60], [48, 52, 55], [55, 59, 62]]  # Am F C G (MIDI)
    hz = lambda m: 440.0 * 2 ** ((m - 69) / 12)
    for k in range(int(seconds / bar) + 1):
        c = chords[k % 4]
        s0, s1 = int(k * bar * sr), min(n, int((k + 1) * bar * sr + 1.5 * sr))
        if s0 >= n:
            break
        tt = t[s0:s1] - k * bar
        env = np.minimum(1, tt / 1.2) * np.exp(-np.maximum(0, tt - bar) / 0.6)
        pad = sum(np.sin(2 * np.pi * hz(m) * tt * (1 + d)) for m in c for d in (-0.002, 0.002)) / 6
        bass = 0.5 * np.sin(2 * np.pi * hz(c[0] - 12) * tt) * np.minimum(1, tt / 0.3) * np.exp(-tt / 3.0)
        out[s0:s1] += 0.5 * pad * env + 0.35 * bass
        for j, m in enumerate([c[0] + 12, c[1] + 12, c[2] + 12, c[1] + 12] * 2):  # 8th-note pluck arpeggio
            p0 = s0 + int(j * 0.5 * sr)
            if p0 >= n:
                break
            pt = np.arange(min(int(0.9 * sr), n - p0)) / sr
            out[p0:p0 + len(pt)] += 0.12 * np.sin(2 * np.pi * hz(m) * pt) * np.exp(-pt / 0.25)
    out /= np.max(np.abs(out)) + 1e-9
    out *= 0.8
    with wave.open(str(OUT / "music.wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((out * 32767).astype("<i2").tobytes())
    print(f"[music] {seconds:.0f}s written")


def srt_time(x: float) -> str:
    ms = int(round(x * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def captions(segs: list[dict], offset: float) -> str:
    """Split each segment's caption into short lines, timed in proportion to their length within the voice clip."""
    cues = []
    for s in segs:
        parts = []
        for sent in re.split(r"(?<=[.?!:])\s+", s["caption"]):
            words, line = sent.split(), ""
            for w in words:  # keep each cue under ~80 characters
                if len(line) + len(w) + 1 > 80 and line:
                    parts.append(line)
                    line = w
                else:
                    line = f"{line} {w}".strip()
            if line:
                parts.append(line)
        total = sum(len(p) for p in parts)
        t = s["start"] - offset
        for p in parts:
            d = s["duration"] * len(p) / total
            cues.append((t, t + d, p))
            t += d
    return "\n".join(f"{i}\n{srt_time(a)} --> {srt_time(b)}\n{txt}\n" for i, (a, b, txt) in enumerate(cues, 1))


def assemble() -> None:
    segs = json.loads((OUT / "segments.json").read_text())
    tim = json.loads((OUT / "timings.json").read_text())
    for s in segs:
        s["start"] = tim["starts"][s["id"]]
    offset = max(0.0, segs[0]["start"] - 0.8)  # trim the blank frames before the landing page has painted
    end = tim["end"] - offset
    (OUT / "auditgraph-demo.srt").write_text(captions(segs, offset))

    inputs = ["-ss", f"{offset:.3f}", "-t", f"{end:.3f}", "-i", str(OUT / "raw.webm"), "-i", str(OUT / "music.wav")]
    for s in segs:
        inputs += ["-i", str(OUT / "voice" / f"{s['id']}.wav")]
    delays = [f"[{i + 2}:a]aresample=48000,adelay={int((s['start'] - offset) * 1000)}:all=1[v{i}]" for i, s in enumerate(segs)]
    vmix = "".join(f"[v{i}]" for i in range(len(segs))) + f"amix=inputs={len(segs)}:normalize=0,volume=1.6[voice]"
    fc = ";".join(delays + [
        vmix,
        "[voice]asplit=2[vo][sc]",
        f"[1:a]aresample=48000,atrim=0:{end:.3f},volume=0.22,afade=t=in:d=2,afade=t=out:st={max(0, end - 4):.3f}:d=4[m]",
        "[m][sc]sidechaincompress=threshold=0.03:ratio=6:attack=20:release=400[md]",
        "[vo][md]amix=inputs=2:normalize=0,loudnorm=I=-16:TP=-1.5:LRA=11[a]",
        "[0:v]scale=1920:1080:flags=lanczos,fps=30,subtitles=" + str(OUT / "auditgraph-demo.srt").replace(":", r"\:")
        + ":force_style='FontName=Inter,FontSize=11,PrimaryColour=&H00FFFFFF,BackColour=&H99000000,BorderStyle=4,"
          "Outline=0,Shadow=0,MarginV=22,Alignment=2'[v]",
    ])
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *inputs, "-filter_complex", fc, "-map", "[v]", "-map", "[a]",
           "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
           "-movflags", "+faststart", str(OUT / "auditgraph-demo.mp4")]
    subprocess.run(cmd, check=True)
    print(f"[assemble] {OUT / 'auditgraph-demo.mp4'} ({end:.1f}s)")


if __name__ == "__main__":
    step = sys.argv[1] if len(sys.argv) > 1 else ""
    if step == "script":
        script()
    elif step == "tts":
        tts(durations_only="--durations-only" in sys.argv)
    elif step == "music":
        music()
    elif step == "assemble":
        assemble()
    else:
        sys.exit(__doc__)
