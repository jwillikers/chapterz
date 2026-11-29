---
name: audiobook-narrators
description: Work out exactly which tracks/chapters of an audiobook each narrator or guest voice appears on (footnote readers, a character voiced by a guest actor, introductions), by listening to the whole file with speaker embeddings and confirming every hit with a whisper.cpp transcript. Use when fixing per-track artist credits and "spoken vocals" relationships on MusicBrainz, or whenever the user asks who reads which part of an audiobook.
---

# Who speaks on which track

Multi-voice audiobooks are usually credited release-wide ("read by A with B and C"), but MusicBrainz wants each track credited with only the narrators actually heard on it. `chapterz-narrators` finds them from the audio, with evidence.

**Deliver a report first** (track, time, transcript snippet per appearance, plus mismatches with the current credits). Edit MusicBrainz only after the user approves.

## Tool

`chapterz-narrators` is the `narrators/` Python package, built by the flake with its dependencies (torch, speechbrain, silero-vad, ffmpeg, tone, whisper.cpp):

```sh
nix build .#chapterz-narrators   # then result/bin/chapterz-narrators, or:
nix run .#chapterz-narrators -- <subcommand> ...
```

You also need a whisper.cpp model, e.g. `ggml-medium.en.bin` from `https://huggingface.co/ggerganov/whisper.cpp`. The ECAPA speaker model (`speechbrain/spkrec-ecapa-voxceleb`, ungated) downloads into the working directory on first `embed`. Keep the working directory (multi-GB WAV, embeddings) in a scratch location, not in the repo.

## Steps

`W=<work dir>`.

1. **Prepare**: `chapterz-narrators prepare book.m4b $W` writes `book.wav` (16 kHz mono) and `chapters.json`. Check the chapter count and lengths match the MusicBrainz tracks so chapter N = track N.

2. **Embed** (long; run in the background): `chapterz-narrators embed $W`. Silero VAD, then ECAPA embeddings on 1.5 s windows at a 0.5 s hop. About 1 h of CPU for 13 h of audio. It checkpoints and resumes, so a run killed for low memory can just be restarted. Check free memory first.

3. **Find anchors**: a few seconds per voice that are certainly that person. Transcribe tracks already credited to them (`transcribe-chapter-starts.nu book.m4b --model ... --full --chapters N`) and pick spans by content: footnotes read as asides, a character by their lines, credits by the announcement ("read by …, with …"). Write `$W/anchors.json` (times inside the track, in seconds):
   ```json
   {"guests": {"Bill Nighy": [[68, 152, 174]],
               "Peter Serafinowicz": [[11, 141.5, 144.5], [11, 170, 173]]},
    "background": [[11, 0, 135], [68, 0, 145]]}
   ```
   `background` is the main narrator. Short anchors are fine if clean; several spans beat one.

4. **Score**: `chapterz-narrators analyze $W --margin 0.10`, then `--margin 0.05` to see near-misses. Each guest's anchors must score far above background (e.g. 0.72 vs 0.18); if not, the anchors are wrong or mixed. The main narrator's character voices are modelled by k-means background clusters so they don't trigger as guests.

5. **Verify every candidate**: `chapterz-narrators verify $W $W/candidates_0.05.json --model ggml-medium.en.bin`. Confirm or reject each by its content (is it a footnote? the character's line?). Spot-check with `ffplay -ss <sec> $W/book.wav`. Rejections are typically the main narrator doing a similar voice. To compare two voices directly (e.g. "is the dedication the footnote reader?"), compare the centroids of their windows' embeddings from `emb.npz`.

6. **Report**, per voice: track, title, in-track time, transcript snippet. Then:
   - mismatches with the current MusicBrainz credits (`ws/2/release/<mbid>?inc=recordings+artist-credits+artist-rels+recording-level-rels&fmt=json`);
   - limits: lines under ~1 s can be missed; give the shortest one found;
   - edition differences: an introduction on Audible may be absent from the Libro.fm file. Report only what this file contains, and check who wrote front matter (a dedication is usually the author's own) before crediting anyone for it.

## Applying it to MusicBrainz (after approval)

Follow https://musicbrainz.org/doc/Style/Specific_types_of_releases/Audiobook:
- Release artist: author, join phrase, all narrators (the cover's join phrases; otherwise "&" between names).
- Track artist: author + only the narrators heard on that track, e.g. `Terry Pratchett read by Jon Culshaw with Bill Nighy`. Update recording artists to match.
- `spoken vocals` relationship per recording for each narrator on it, not release-level. Credit the role in the attribute's "credited as" (`footnotes`, `Death`, `dedication`).

Bulk edits in the release editor are faster by script than by hand: `MB.releaseEditor.rootField.release().mediums()[0].tracks()` → per track `artistCredit({names: [{artist, name, joinPhrase}, …]})` (reuse artist objects from existing credits), `updateRecordingArtist(true)`, `name(...)`, `updateRecordingTitle(true)`. Check the Edit note tab's preview before submitting. Typing a long edit note there re-renders every preview per keystroke and can freeze the tab for minutes on big releases; set the textarea via the native value setter plus an `input` event instead. In the relationship editor, "Load all tracks…" first, tick recordings, and use "Batch-add a relationship to recordings".
