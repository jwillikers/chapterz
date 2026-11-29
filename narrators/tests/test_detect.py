import numpy as np
import pytest

from chapterz_narrators.detect import background_centroids, centroid, guest_hits, merge_hits, normalize


def voices(seed=0, dim=16):
    """Three well-separated synthetic voices and a sampler for noisy embeddings of each."""
    rng = np.random.default_rng(seed)
    basis = normalize(rng.normal(size=(3, dim)))

    def sample(v, n):
        return normalize(basis[v] + 0.15 * rng.normal(size=(n, dim)))

    return basis, sample


def test_normalize_and_centroid():
    x = np.array([[3.0, 4.0], [0.0, 2.0]])
    assert np.linalg.norm(normalize(x), axis=1) == pytest.approx([1, 1])
    assert np.linalg.norm(centroid(normalize(x))) == pytest.approx(1)


def test_centroid_needs_anchors():
    with pytest.raises(ValueError, match="anchor"):
        centroid(np.zeros((0, 4)))


def test_background_drops_guest_like_clusters():
    basis, sample = voices()
    # Mostly the main narrator (voice 0) with a little of guest voice 1.
    emb = np.vstack([sample(0, 400), sample(1, 40)])
    guest = {"guest": centroid(sample(1, 20))}
    bg = background_centroids(emb, guest, centroid(sample(0, 20)), clusters=6)
    assert (bg @ guest["guest"]).max() <= 0.6
    assert (bg @ basis[0]).max() > 0.9


def test_guest_hits_margin_and_exclusivity():
    background = np.array([0.2, 0.2, 0.2, 0.5])
    scores = {"a": np.array([0.5, 0.25, 0.6, 0.55]), "b": np.array([0.1, 0.1, 0.7, 0.1])}
    hits = guest_hits(scores, background, margin=0.1)
    assert hits["a"].tolist() == [True, False, False, False]  # window 2 goes to b, the closer guest
    assert hits["b"].tolist() == [False, False, True, False]


def test_end_to_end_synthetic_book():
    """A guest heard in two tracks is found there and nowhere else."""
    _, sample = voices(seed=1)
    labels = np.zeros(300, dtype=int)
    labels[50:56] = 1  # guest in track 1
    labels[220:224] = 1  # guest in track 3
    emb = np.vstack([sample(v, 1) for v in labels])
    start = np.arange(300) * 0.5
    end = start + 1.5
    cstart = np.array([0.0, 60.0, 100.0])
    track = np.searchsorted(cstart, start, side="right")
    guest = centroid(emb[50:53])
    bg = background_centroids(emb, {"g": guest}, centroid(emb[:40]), clusters=8)
    scores = {"g": emb @ guest}
    sb = (emb @ bg.T).max(1)
    hit = guest_hits(scores, sb, margin=0.1)["g"]
    segs = merge_hits(hit, start, end, track, scores["g"] - sb, cstart)
    assert [(s["track"], s["n"]) for s in segs] == [(1, 6), (3, 4)]
    assert segs[1]["tstart"] == pytest.approx(110 - 100)


def test_merge_hits_splits_on_gap_and_track():
    hit = np.array([True, True, False, False, False, True, True])
    start = np.array([0.0, 0.5, 1.0, 1.5, 2.0, 4.0, 4.5])
    end = start + 1.5
    track = np.array([1, 1, 1, 1, 1, 1, 2])
    margin = np.array([0.2, 0.4, 0, 0, 0, 0.3, 0.1])
    segs = merge_hits(hit, start, end, track, margin, np.array([0.0, 4.5]))
    assert segs == [
        {"track": 1, "start": 0.0, "end": 2.0, "n": 2, "score": 0.4, "tstart": 0.0},
        {"track": 1, "start": 4.0, "end": 5.5, "n": 1, "score": 0.3, "tstart": 4.0},
        {"track": 2, "start": 4.5, "end": 6.0, "n": 1, "score": 0.1, "tstart": 0.0},
    ]


def test_merge_hits_none():
    assert merge_hits(np.zeros(3, bool), np.zeros(3), np.ones(3), np.ones(3, int), np.zeros(3), np.array([0.0])) == []
