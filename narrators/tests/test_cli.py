import json

import numpy as np
import pytest

from chapterz_narrators.cli import analyze, main
from chapterz_narrators.detect import normalize


def test_analyze_writes_candidates(tmp_path):
    rng = np.random.default_rng(2)
    basis = normalize(rng.normal(size=(2, 16)))
    labels = np.zeros(200, dtype=int)
    labels[120:126] = 1
    emb = normalize(basis[labels] + 0.15 * rng.normal(size=(200, 16)))
    start = np.arange(200) * 0.5
    np.savez(tmp_path / "emb.npz", emb=emb, start=start, end=start + 1.5)
    (tmp_path / "chapters.json").write_text(
        json.dumps([{"n": 1, "title": "A", "start": 0, "len": 50}, {"n": 2, "title": "B", "start": 50, "len": 51.5}])
    )
    (tmp_path / "anchors.json").write_text(
        json.dumps({"guests": {"Guest": [[2, 10, 11.6]]}, "background": [[1, 0, 40]]})
    )
    path = analyze(tmp_path, margin=0.1)
    cands = json.loads(path.read_text())
    assert [(s["track"], round(s["tstart"], 1)) for s in cands["Guest"]] == [(2, 10.0)]


def test_cli_requires_subcommand():
    with pytest.raises(SystemExit):
        main([])


def test_verify_requires_model(tmp_path):
    with pytest.raises(SystemExit):
        main(["verify", str(tmp_path), str(tmp_path / "c.json")])
