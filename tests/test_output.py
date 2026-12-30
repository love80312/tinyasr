from asmr_engine.output import build_srt_cues, render_srt, render_txt


def test_japanese_txt_does_not_insert_spaces():
    words = [
        {"text": "こんにちは", "start": 0.1, "end": 0.5},
        {"text": "。", "start": 0.5, "end": 0.6},
    ]
    assert render_txt(words, "ja") == "こんにちは。\n"


def test_srt_splits_on_long_gap_and_preserves_times():
    words = [
        {"text": "こんにちは", "start": 0.1, "end": 0.8},
        {"text": "お元気ですか", "start": 2.0, "end": 2.8},
    ]
    cues = build_srt_cues(words, "ja", split_gap_seconds=0.8)
    assert len(cues) == 2
    result = render_srt(words, "ja")
    assert "00:00:00,100 --> 00:00:00,800" in result
    assert "00:00:02,000 --> 00:00:02,800" in result


def test_srt_builder_omits_invalid_zero_or_negative_duration_words():
    words = [
        {"text": "有效", "start": 0.1, "end": 0.5},
        {"text": "零長度", "start": 1.0, "end": 1.0},
        {"text": "負長度", "start": 2.0, "end": 1.0},
    ]
    cues = build_srt_cues(words, "ja")
    assert cues == [(0.1, 0.5, "有效")]
