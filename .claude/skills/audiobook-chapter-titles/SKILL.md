---
name: audiobook-chapter-titles
description: Fetch an audiobook's chapters with chapterz.nu and replace generic chapter names ("Track 001", "Chapter 1") with the real titles, recovered by transcribing each chapter's opening with whisper.cpp and verified against the ebook's table of contents. Use when preparing chapters for a MusicBrainz release, a chapters.txt for embedding, or when checking/updating chapter titles of an m4b, Audible ASIN, or existing MusicBrainz release.
---

# Audiobook chapter titles

Goal: a chapter list whose **timings come from the audio file** and whose **titles come from the book**, in the house style of the series, ready for MusicBrainz or `embed-chapterz.nu`.

## 1. Fetch the chapters

```sh
nu chapterz.nu book.m4b --format debug          # index, title, duration
nu chapterz.nu book.m4b                         # MusicBrainz track-parser format
nu chapterz.nu <ASIN|MusicBrainz release URL>   # other sources
```

- Use the m4b you actually have for timings. Libro.fm/publisher files and Audible differ in length (Audible adds intro/outro blurbs), so never mix timings across editions, and leave the Audible ASIN off non-Audible releases.
- chapterz renames chapters that look default. If the titles are already real, stop after step 4's style check.
- For an existing MusicBrainz release of an earlier volume, fetch it too (`nu chapterz.nu <release URL>`) to copy its title style exactly.

## 2. Recover titles from the audio

Narrators read the headings aloud. Transcribe the first ~25 s of every chapter:

```sh
nix build .#chapterz
result/bin/transcribe-chapter-starts.nu book.m4b --model ~/.cache/whisper/ggml-base.en.bin > starts.txt
```

Output is one line per chapter: number, current title, transcript (tab-separated).

- The packaged script brings its own ffmpeg, tone and whisper.cpp (`whisper-cli`). Run directly with `nu`, it needs them on PATH (`nix shell nixpkgs#whisper-cpp nixpkgs#ffmpeg`); `--whisper` points at another binary.
- Models: `ggml-base.en.bin` is enough for headings; use `ggml-medium.en.bin` for names/odd words. Download from `https://huggingface.co/ggerganov/whisper.cpp/resolve/main/<model>`.
- `--lead-in` (default 3 s) starts each clip early: headings sometimes fall just before the chapter marker. If a clip starts mid-sentence or with "1.", look earlier.
- `--chapters 1,5,12` limits the run; `--full` transcribes whole chapters. Use `--full` on opening/closing credits: they name the production credits (producer, post-production studio, ℗/© holders) worth adding as relationships.

## 3. Verify against the book's table of contents

Transcripts mishear names and drop punctuation, and narrators sometimes skip part labels. Cross-check every title:

1. **Amazon Kindle "Read sample"** (best): the reader's table-of-contents panel lists full titles including part labels. The text isn't extractable; read it from screenshots via Claude in Chrome.
2. **Google Books preview** (`https://books.google.com/books?vid=ISBN<ebook ISBN>`): the page dropdown lists sections but truncates long titles. The Books API quota is often exhausted; use the browser.
3. Publisher sites, retailer "look inside" pages, fan wikis (some block automated fetches).

Report any chapter you could not confirm instead of guessing.

## 4. Apply the series style

- Match the earlier volume's MusicBrainz release character-for-character (e.g. Yen Press *Omniscient Reader's Viewpoint*: `Episode 19: Singularity (Part II) 5`; numbering continues across volumes when an episode is split).
- Otherwise follow https://musicbrainz.org/doc/Style/Specific_types_of_releases/Audiobook:
  - `Chapter X: "Title"`, split chapters `Chapter X: "Title", Part N`, several chapters `Chapters X-Y`, no chapter boundaries `Part N`, a track spanning a boundary `A / B`.
  - Keep `Opening Credits` / `Closing Credits` and front matter (`Dedication`, `Introduction`) as the file names them.
- Use Unicode punctuation (’ “ ” … –). On MusicBrainz the user's "Guess punctuation" userscript does this; otherwise convert by hand.

## 5. Output

- **MusicBrainz**: paste `nu chapterz.nu book.m4b` output (with corrected titles) into *Add medium → Track parser*. For an mp3 release made from the same audiobook, reuse the m4b's titles and timings, and add the `chapters` tag.
- **Embed in the m4b**: write a `chapters.txt` (`nu chapterz.nu book.m4b --format chapters.txt`), fix titles, then `nu embed-chapterz.nu chapters.txt book.m4b`.
- Show the user the final list (and anything unverified) before editing MusicBrainz or files.
