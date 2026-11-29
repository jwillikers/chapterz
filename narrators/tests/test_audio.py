import io
import struct
import wave

import pytest

from chapterz_narrators.audio import merge_segments, pcm_data_offset, windows


def wav_bytes(frames: bytes = b"\x01\x00\x02\x00") -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(frames)
    return buf.getvalue()


def chunk(chunk_id: bytes, payload: bytes) -> bytes:
    pad = b"\x00" if len(payload) % 2 else b""
    return chunk_id + struct.pack("<I", len(payload)) + payload + pad


class TestPcmDataOffset:
    def test_plain_wav(self):
        data = wav_bytes()
        off = pcm_data_offset(data)
        assert off == 44
        assert data[off:] == b"\x01\x00\x02\x00"

    def test_skips_extra_chunks(self):
        # ffmpeg writes a LIST chunk before data; an odd-sized chunk must be padded.
        fmt = wav_bytes()[12:36]
        body = b"WAVE" + fmt + chunk(b"LIST", b"INFOx") + chunk(b"data", b"\x05\x00")
        data = b"RIFF" + struct.pack("<I", len(body)) + body
        off = pcm_data_offset(data)
        assert data[off:] == b"\x05\x00"

    def test_ignores_data_text_inside_other_chunks(self):
        fmt = wav_bytes()[12:36]
        body = b"WAVE" + fmt + chunk(b"LIST", b"data....") + chunk(b"data", b"\x07\x00")
        data = b"RIFF" + struct.pack("<I", len(body)) + body
        assert data[pcm_data_offset(data) :] == b"\x07\x00"

    def test_rejects_non_wav(self):
        with pytest.raises(ValueError, match="RIFF"):
            pcm_data_offset(b"ID3\x04" + b"\x00" * 60)

    def test_missing_data_chunk(self):
        with pytest.raises(ValueError, match="data chunk"):
            pcm_data_offset(wav_bytes()[:36])


class TestMergeSegments:
    def test_empty(self):
        assert merge_segments([]) == []

    def test_merges_small_gaps_only(self):
        assert merge_segments([(0, 1), (1.2, 2), (2.5, 3)]) == [(0, 2), (2.5, 3)]

    def test_gap_threshold_is_exclusive(self):
        assert merge_segments([(0, 1), (1.3, 2)], max_gap=0.3) == [(0, 1), (1.3, 2)]

    def test_contained_segment_keeps_later_end(self):
        assert merge_segments([(0, 5), (1, 2)]) == [(0, 5)]


class TestWindows:
    def test_skips_short_segments(self):
        assert windows([(0, 0.5)]) == []

    def test_short_segment_is_one_window(self):
        assert windows([(10, 11)]) == [(10, 11)]
        assert windows([(10, 11.5)]) == [(10, 11.5)]

    def test_hops_and_covers_the_tail(self):
        w = windows([(0, 3.4)])
        assert w[:4] == [(0, 1.5), (0.5, 2.0), (1.0, 2.5), (1.5, 3.0)]
        assert w[4] == pytest.approx((1.9, 3.4))
        assert len(w) == 5

    def test_no_extra_window_for_a_tail_under_a_quarter_second(self):
        assert windows([(0, 3.2)]) == [(0, 1.5), (0.5, 2.0), (1.0, 2.5), (1.5, 3.0)]

    def test_all_windows_inside_their_segment(self):
        speech = [(0, 0.9), (5, 9.37), (20, 21.2)]
        for s, e in windows(speech):
            assert any(a - 1e-9 <= s and e <= b + 1e-9 for a, b in speech)
            assert e - s <= 1.5 + 1e-9
