#!/usr/bin/env nu

# Parse a comma-separated list of chapter numbers, e.g. "1,5, 12". An empty string means all chapters.
export def parse_chapter_list []: string -> list<int> {
  let input = $in | str trim
  if ($input | is-empty) {
    return []
  }
  $input | split row "," | each {|n| $n | str trim | into int }
}

# Whether the 1-based chapter number is selected by a chapter list from parse_chapter_list.
export def chapter_selected [selection: list<int>]: int -> bool {
  ($selection | is-empty) or ($in in $selection)
}

# The clip to transcribe for a chapter from tone, whose start and length are in milliseconds.
# The clip begins lead_in seconds early, but never before the start of the file.
export def clip_window [
  --seconds: number = 25 # Length of the clip after the chapter marker
  --lead-in: number = 3 # Seconds before the chapter marker to include
  --full # Cover the whole chapter instead of the first --seconds
]: record -> record<start: float, length: float> {
  let chapter = $in
  let marker = $chapter.start / 1000
  let start = [0.0 ($marker - $lead_in)] | math max
  let after = if $full { $chapter.length / 1000 } else { $seconds }
  {start: ($start | into float) length: (($marker - $start) + $after | into float)}
}

# Collapse whisper output to a single line.
export def clean_transcript []: string -> string {
  $in | lines | each { str trim } | where {|l| $l | is-not-empty } | str join " "
}

# One tab-separated output line: chapter number, current title, transcript.
export def format_transcript_line [number: int title: string]: string -> string {
  $"($number)\t($title)\t($in | clean_transcript)"
}

# Transcribe the opening seconds of every chapter of an m4b with whisper.cpp, so spoken chapter headings can be recovered.
# Prints one line per chapter: number, current title and transcript, separated by tabs.
def main [
  m4b: path # The audiobook
  --model: path # whisper.cpp ggml model, e.g. ggml-base.en.bin
  --seconds: int = 25 # How much of each chapter to transcribe
  --lead-in: int = 3 # Start this many seconds before each chapter marker
  --whisper: string = "whisper-cli" # whisper.cpp CLI binary
  --chapters: string = "" # Only these chapter numbers, e.g. "1,5,12"; default all
  --full # Transcribe whole chapters instead of the first --seconds
] {
  if $model == null {
    error make {msg: "--model is required"}
  }
  let selection = $chapters | parse_chapter_list
  let tmp = mktemp --directory
  let out = (
    ^tone dump --format json $m4b
    | from json
    | get meta.chapters
    | enumerate
    | each {|c|
      let number = $c.index + 1
      if ($number | chapter_selected $selection) {
        let clip = if $full {
          $c.item | clip_window --lead-in $lead_in --full
        } else {
          $c.item | clip_window --lead-in $lead_in --seconds $seconds
        }
        let wav = $tmp | path join $"($number).wav"
        ^ffmpeg -loglevel error -y -ss $clip.start -t $clip.length -i $m4b -ar 16000 -ac 1 -c:a pcm_s16le $wav
        let text = ^$whisper -m $model -f $wav -nt -np | complete | get stdout
        rm $wav
        $text | format_transcript_line $number $c.item.title
      }
    }
    | compact
    | str join "\n"
  )
  rm --recursive $tmp
  $out
}
