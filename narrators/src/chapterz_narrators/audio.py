"""Pure helpers for audio layout: WAV parsing, speech segments and analysis windows."""

import struct
from collections.abc import Iterable

SAMPLE_RATE = 16000

Segment = tuple[float, float]


def pcm_data_offset(header: bytes) -> int:
    """Byte offset of the sample data in a RIFF/WAVE file, by walking its chunks.

    ``header`` must contain at least the chunks preceding ``data`` (the first few KiB are plenty).
    """
    if header[:4] != b"RIFF" or header[8:12] != b"WAVE":
        raise ValueError("not a RIFF/WAVE file")
    pos = 12
    while pos + 8 <= len(header):
        chunk_id = header[pos : pos + 4]
        (size,) = struct.unpack_from("<I", header, pos + 4)
        if chunk_id == b"data":
            return pos + 8
        pos += 8 + size + (size & 1)  # chunks are word aligned
    raise ValueError("no data chunk in the header")


def merge_segments(segments: Iterable[Segment], max_gap: float = 0.3) -> list[Segment]:
    """Merge time-ordered speech segments separated by less than ``max_gap`` seconds."""
    merged: list[list[float]] = []
    for start, end in segments:
        if merged and start - merged[-1][1] < max_gap:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return [(s, e) for s, e in merged]


def windows(speech: Iterable[Segment], size: float = 1.5, hop: float = 0.5, min_length: float = 0.8) -> list[Segment]:
    """Fixed-size analysis windows covering each speech segment.

    Segments shorter than ``min_length`` are skipped, segments up to ``size`` become one window,
    and longer segments get windows every ``hop`` seconds plus one flush with the end, so the
    tail of every segment is covered.
    """
    out: list[Segment] = []
    eps = 1e-6
    for start, end in speech:
        length = end - start
        if length < min_length:
            continue
        if length <= size:
            out.append((start, end))
            continue
        t = start
        while t + size <= end + eps:
            out.append((t, t + size))
            t += hop
        if out[-1][1] < end - 0.25:
            out.append((end - size, end))
    return out
