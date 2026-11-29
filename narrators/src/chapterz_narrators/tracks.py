"""Mapping between whole-book time and track (chapter) positions."""

from collections.abc import Iterable, Sequence
from typing import Any

import numpy as np

Span = Sequence[float]  # [track number, start s, end s], times inside the track


def chapters_from_tone(dump: dict[str, Any]) -> list[dict[str, Any]]:
    """Chapter table from ``tone dump --format json`` output: number, title, start and length in seconds."""
    return [
        {"n": i + 1, "title": c["title"], "start": c["start"] / 1000, "len": c["length"] / 1000}
        for i, c in enumerate(dump["meta"]["chapters"])
    ]


def track_positions(times: np.ndarray, chapter_starts: Sequence[float]) -> tuple[np.ndarray, np.ndarray]:
    """1-based track number and position inside that track for each book time."""
    starts = np.asarray(chapter_starts, dtype=float)
    track = np.searchsorted(starts, times, side="right")
    if np.any(track == 0):
        raise ValueError("time before the first chapter")
    return track, times - starts[track - 1]


def select_spans(
    track: np.ndarray, track_pos: np.ndarray, duration: np.ndarray, spans: Iterable[Span], slack: float = 0.3
) -> np.ndarray:
    """Mask of windows lying inside any of the spans, allowing ``slack`` seconds past a span's end."""
    mask = np.zeros(len(track), dtype=bool)
    for n, a, b in spans:
        mask |= (track == n) & (track_pos >= a) & (track_pos + duration <= b + slack)
    return mask


def format_time(seconds: float) -> str:
    """m:ss, or h:mm:ss from an hour."""
    s = int(seconds)
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"
