"""Score speaker embeddings against voiceprints and turn hits into per-track segments."""

from collections.abc import Mapping

import numpy as np
from sklearn.cluster import KMeans


def normalize(x: np.ndarray) -> np.ndarray:
    """Scale vectors (rows) to unit length."""
    return x / np.linalg.norm(x, axis=-1, keepdims=True)


def centroid(embeddings: np.ndarray) -> np.ndarray:
    """Unit-length mean of unit-length embeddings."""
    if len(embeddings) == 0:
        raise ValueError("no embeddings for this voiceprint; check the anchor spans")
    return normalize(embeddings.mean(0))


def background_centroids(
    embeddings: np.ndarray,
    guests: Mapping[str, np.ndarray],
    main_narrator: np.ndarray,
    clusters: int = 24,
    max_guest_similarity: float = 0.6,
    sample: int = 20000,
    seed: int = 0,
) -> np.ndarray:
    """Voiceprints for the main narrator.

    A narrator performs many character voices, so one centroid isn't enough. Cluster a random
    sample of the whole book (overwhelmingly the main narrator) and drop clusters that resemble a
    guest, then add the main narrator's anchor centroid.
    """
    rng = np.random.default_rng(seed)
    idx = rng.choice(len(embeddings), size=min(sample, len(embeddings)), replace=False)
    k = min(clusters, len(idx))
    km = KMeans(n_clusters=k, n_init=4, random_state=seed).fit(embeddings[idx])
    keep = [c for c in normalize(km.cluster_centers_) if all(c @ g <= max_guest_similarity for g in guests.values())]
    return np.vstack([*keep, main_narrator])


def guest_hits(scores: Mapping[str, np.ndarray], background: np.ndarray, margin: float) -> dict[str, np.ndarray]:
    """Windows where a guest beats the background by ``margin`` and beats every other guest."""
    hits = {}
    for name, s in scores.items():
        hit = s - background > margin
        for other, o in scores.items():
            if other != name:
                hit &= s > o
        hits[name] = hit
    return hits


def merge_hits(
    hit: np.ndarray,
    start: np.ndarray,
    end: np.ndarray,
    track: np.ndarray,
    margin_score: np.ndarray,
    chapter_starts: np.ndarray,
    max_gap: float = 1.0,
) -> list[dict]:
    """Merge hit windows within ``max_gap`` seconds on the same track into segments."""
    segments: list[dict] = []
    for i in np.flatnonzero(hit):
        last = segments[-1] if segments else None
        if last and start[i] - last["end"] <= max_gap and track[i] == last["track"]:
            last["end"] = float(end[i])
            last["n"] += 1
            last["score"] = max(last["score"], float(margin_score[i]))
        else:
            segments.append(
                {
                    "track": int(track[i]),
                    "start": float(start[i]),
                    "end": float(end[i]),
                    "n": 1,
                    "score": float(margin_score[i]),
                }
            )
    for s in segments:
        s["tstart"] = s["start"] - float(chapter_starts[s["track"] - 1])
    return segments
