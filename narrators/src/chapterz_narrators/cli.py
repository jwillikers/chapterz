"""chapterz-narrators: find which audiobook tracks each narrator or guest voice appears on.

Subcommands, run in order on one working directory:

    prepare BOOK.m4b DIR   decode to 16 kHz mono WAV and write chapters.json
    embed DIR              voice activity detection + ECAPA speaker embeddings (slow; resumable)
    analyze DIR [--margin] score windows against the voiceprints in DIR/anchors.json
    verify DIR CANDIDATES  transcribe every candidate segment with whisper.cpp
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

from .audio import SAMPLE_RATE, merge_segments, pcm_data_offset, windows
from .detect import background_centroids, centroid, guest_hits, merge_hits, normalize
from .tracks import chapters_from_tone, format_time, select_spans, track_positions


def log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def prepare(m4b: Path, work: Path) -> None:
    work.mkdir(parents=True, exist_ok=True)
    dump = json.loads(
        subprocess.run(
            ["tone", "dump", "--format", "json", str(m4b)], check=True, capture_output=True, text=True
        ).stdout
    )
    chapters = chapters_from_tone(dump)
    (work / "chapters.json").write_text(json.dumps(chapters, indent=1))
    log(f"{len(chapters)} chapters")
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(m4b),
            "-ar",
            str(SAMPLE_RATE),
            "-ac",
            "1",
            "-c:a",
            "pcm_s16le",
            str(work / "book.wav"),
        ],
        check=True,
    )


def detect_speech(wav: Path, block_seconds: int = 600) -> list[tuple[float, float]]:
    import soundfile as sf
    import torch
    from silero_vad import get_speech_timestamps, load_silero_vad

    vad = load_silero_vad()
    speech = []
    block = block_seconds * SAMPLE_RATE
    with sf.SoundFile(wav) as f:
        for off in range(0, f.frames, block):
            f.seek(off)
            x = f.read(min(block, f.frames - off), dtype="float32")
            ts = get_speech_timestamps(
                torch.from_numpy(x), vad, sampling_rate=SAMPLE_RATE, min_silence_duration_ms=150, speech_pad_ms=30
            )
            speech += [((off + s["start"]) / SAMPLE_RATE, (off + s["end"]) / SAMPLE_RATE) for s in ts]
            log(f"vad {(off + block) / SAMPLE_RATE / 3600:.2f} h")
    return merge_segments(speech)


def embed(work: Path, batch: int = 32, checkpoint_every: int = 100) -> None:
    import soundfile as sf
    import torch
    from speechbrain.inference.speaker import EncoderClassifier

    torch.set_num_threads(os.cpu_count() or 4)
    wav = work / "book.wav"
    info = sf.info(wav)
    if info.samplerate != SAMPLE_RATE or info.channels != 1 or info.subtype != "PCM_16":
        raise SystemExit(f"{wav} must be 16 kHz mono 16-bit PCM; run prepare")

    vad_path = work / "vad.json"
    if vad_path.exists():
        speech = [tuple(s) for s in json.loads(vad_path.read_text())]
    else:
        speech = detect_speech(wav)
        vad_path.write_text(json.dumps(speech))
    log(f"{len(speech)} speech segments, {sum(e - s for s, e in speech) / 3600:.2f} h of speech")

    wins = windows(speech)
    log(f"{len(wins)} windows")
    enc = EncoderClassifier.from_hparams(
        source="speechbrain/spkrec-ecapa-voxceleb", savedir=str(work / "ecapa"), run_opts={"device": "cpu"}
    )
    with wav.open("rb") as fh:
        offset = pcm_data_offset(fh.read(65536))
    audio = np.memmap(wav, dtype="<i2", mode="r", offset=offset)
    length = int(1.5 * SAMPLE_RATE)
    embs = np.zeros((len(wins), 192), dtype=np.float32)

    ckpt = work / "emb_partial.npz"
    first = 0
    if ckpt.exists():
        part = np.load(ckpt)
        first = int(part["done"])
        embs[:first] = part["emb"][:first]
        log(f"resuming at window {first}")
    t0 = time.time()
    with torch.inference_mode():
        for i in range(first, len(wins), batch):
            chunk = wins[i : i + batch]
            x = np.zeros((len(chunk), length), dtype=np.float32)
            lens = np.zeros(len(chunk), dtype=np.float32)
            for j, (s, e) in enumerate(chunk):
                a = int(s * SAMPLE_RATE)
                seg = audio[a : a + min(length, int((e - s) * SAMPLE_RATE))].astype(np.float32) / 32768.0
                x[j, : len(seg)] = seg
                lens[j] = len(seg) / length
            embs[i : i + len(chunk)] = enc.encode_batch(torch.from_numpy(x), torch.from_numpy(lens)).squeeze(1).numpy()
            done = i + len(chunk)
            if (i // batch) % checkpoint_every == 0:
                tmp = work / "emb_partial.tmp.npz"
                np.savez(tmp, emb=embs[:done], done=done)
                tmp.replace(ckpt)
                rate = (done - first) / max(time.time() - t0, 1e-9)
                log(f"emb {done}/{len(wins)}  {rate:.0f} win/s  eta {(len(wins) - done) / rate / 60:.1f} min")
    np.savez(work / "emb.npz", emb=embs, start=np.array([s for s, _ in wins]), end=np.array([e for _, e in wins]))
    ckpt.unlink(missing_ok=True)
    log("done")


def analyze(work: Path, margin: float) -> Path:
    z = np.load(work / "emb.npz")
    emb = normalize(z["emb"])
    start, end = z["start"], z["end"]
    chapters = json.loads((work / "chapters.json").read_text())
    cstart = np.array([c["start"] for c in chapters])
    track, track_pos = track_positions(start, cstart)
    dur = end - start

    anchors = json.loads((work / "anchors.json").read_text())
    masks = {g: select_spans(track, track_pos, dur, spans) for g, spans in anchors["guests"].items()}
    main_mask = select_spans(track, track_pos, dur, anchors["background"])
    for g, m in masks.items():
        log(f"anchor windows {g}: {m.sum()}")
    log(f"anchor windows background: {main_mask.sum()}")
    voices = {g: centroid(emb[m]) for g, m in masks.items()}
    bg = background_centroids(emb, voices, centroid(emb[main_mask]))
    log(f"{len(bg)} background voiceprints")

    scores = {g: emb @ v for g, v in voices.items()}
    sb = (emb @ bg.T).max(1)
    for name, m in [*masks.items(), ("background", main_mask)]:
        parts = "  ".join(f"{g} {scores[g][m].mean():.2f}" for g in voices)
        log(f"{name} anchors: {parts}  bg {sb[m].mean():.2f}")
    log("Each guest's anchors should score far above bg; if not, fix the anchor spans.")

    out = {}
    for g, hit in guest_hits(scores, sb, margin).items():
        segs = merge_hits(hit, start, end, track, scores[g] - sb, cstart)
        out[g] = segs
        print(f"{g}: {len(segs)} segments on tracks {sorted({s['track'] for s in segs})}")
    path = work / f"candidates_{margin:.2f}.json"
    path.write_text(json.dumps(out, indent=1))
    log(f"wrote {path}")
    return path


def verify(work: Path, candidates: Path, model: Path, whisper: str, pad: float) -> None:
    wav = work / "book.wav"
    cands = json.loads(candidates.read_text())
    with tempfile.TemporaryDirectory() as tmp:
        clip = Path(tmp) / "clip.wav"
        for guest, segs in cands.items():
            for s in segs:
                begin = max(0.0, s["start"] - pad)
                subprocess.run(
                    [
                        "ffmpeg",
                        "-loglevel",
                        "error",
                        "-y",
                        "-ss",
                        f"{begin:.2f}",
                        "-t",
                        f"{s['end'] + pad - begin:.2f}",
                        "-i",
                        str(wav),
                        str(clip),
                    ],
                    check=True,
                )
                r = subprocess.run(
                    [whisper, "-m", str(model), "-f", str(clip), "-nt", "-np"],
                    capture_output=True,
                    text=True,
                    check=True,
                )
                print(
                    f"[{guest}] track {s['track']} @ {format_time(s['tstart'])}  n={s['n']} "
                    f"margin={s['score']:.2f}\n    {' '.join(r.stdout.split())}",
                    flush=True,
                )


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(
        prog="chapterz-narrators", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = p.add_subparsers(dest="cmd", required=True)
    sp = sub.add_parser("prepare", help="decode the m4b and write chapters.json")
    sp.add_argument("m4b", type=Path)
    sp.add_argument("dir", type=Path)
    sp = sub.add_parser("embed", help="speech detection and speaker embeddings")
    sp.add_argument("dir", type=Path)
    sp = sub.add_parser("analyze", help="score against anchors.json and list candidates")
    sp.add_argument("dir", type=Path)
    sp.add_argument("--margin", type=float, default=0.10, help="guest score must beat the background by this much")
    sp = sub.add_parser("verify", help="transcribe candidate segments")
    sp.add_argument("dir", type=Path)
    sp.add_argument("candidates", type=Path)
    sp.add_argument("--model", type=Path, required=True, help="whisper.cpp ggml model")
    sp.add_argument("--whisper", default=shutil.which("whisper-cli") or "whisper-cli")
    sp.add_argument("--pad", type=float, default=1.0, help="seconds of context around each segment")
    a = p.parse_args(argv)
    if a.cmd == "prepare":
        prepare(a.m4b, a.dir)
    elif a.cmd == "embed":
        embed(a.dir)
    elif a.cmd == "analyze":
        analyze(a.dir, a.margin)
    else:
        verify(a.dir, a.candidates, a.model, a.whisper, a.pad)
