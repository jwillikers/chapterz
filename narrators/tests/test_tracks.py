import numpy as np
import pytest

from chapterz_narrators.tracks import chapters_from_tone, format_time, select_spans, track_positions


def test_chapters_from_tone():
    dump = {
        "meta": {
            "chapters": [
                {"start": 0, "length": 150000, "title": "Opening Credits / Dedication"},
                {"start": 150000, "length": 52000, "title": "Part 1"},
            ]
        }
    }
    assert chapters_from_tone(dump) == [
        {"n": 1, "title": "Opening Credits / Dedication", "start": 0.0, "len": 150.0},
        {"n": 2, "title": "Part 1", "start": 150.0, "len": 52.0},
    ]


def test_track_positions():
    track, track_pos = track_positions(np.array([0.0, 149.9, 150.0, 300.5]), [0, 150, 202])
    assert track.tolist() == [1, 1, 2, 3]
    assert track_pos.tolist() == pytest.approx([0.0, 149.9, 0.0, 98.5])


def test_track_positions_before_first_chapter():
    with pytest.raises(ValueError, match="before the first chapter"):
        track_positions(np.array([1.0]), [5.0])


def test_select_spans():
    track = np.array([1, 1, 2, 2, 2])
    track_pos = np.array([10.0, 20.0, 10.0, 14.0, 30.0])
    dur = np.full(5, 1.5)
    mask = select_spans(track, track_pos, dur, [[2, 9, 15.2], [1, 0, 5]])
    # Track 2 at 14.0 ends at 15.5, within the 0.3 s slack past 15.2.
    assert mask.tolist() == [False, False, True, True, False]


def test_select_spans_no_slack():
    mask = select_spans(np.array([2]), np.array([14.0]), np.array([1.5]), [[2, 9, 15.2]], slack=0)
    assert not mask.any()


@pytest.mark.parametrize(
    ("seconds", "text"),
    [(0, "0:00"), (59.9, "0:59"), (76, "1:16"), (1615, "26:55"), (3600, "1:00:00"), (48293, "13:24:53")],
)
def test_format_time(seconds, text):
    assert format_time(seconds) == text
