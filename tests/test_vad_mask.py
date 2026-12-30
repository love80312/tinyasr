import numpy as np

from asmr_engine.config import VADConfig
from asmr_engine.asmr_vad import (
    AsmrVAD,
    combine_20ms_to_40ms,
    probabilities_to_mask,
    sigmoid_logits,
)


class _FakeValue:
    def __init__(self, name, shape):
        self.name = name
        self.shape = shape


class _FakeSession:
    def __init__(self, logits=None):
        self.logits = logits if logits is not None else np.full((1, 1500), 10.0, dtype=np.float32)
        self.calls = 0

    def get_inputs(self):
        return [_FakeValue("input_features", [1, 80, 3000])]

    def get_outputs(self):
        return [_FakeValue("frame_logits", [1, 1500])]

    def run(self, names, feed):
        assert names == ["frame_logits"]
        assert feed["input_features"].shape == (1, 80, 3000)
        self.calls += 1
        return [self.logits]


class _FakeFeatures:
    def __call__(self, audio):
        assert audio.ndim == 1
        return np.zeros((1, 80, 3000), dtype=np.float32)


def test_sigmoid_is_stable_for_extreme_logits():
    actual = sigmoid_logits(np.array([-1000.0, 0.0, 1000.0], dtype=np.float32))
    assert np.all(np.isfinite(actual))
    assert actual[0] == 0.0
    assert actual[1] == 0.5
    assert actual[2] == 1.0


def test_or_pairing_keeps_single_positive_20ms_frame():
    mask = np.array([0, 1, 0, 0, 1], dtype=np.uint8)
    result = combine_20ms_to_40ms(mask, sample_count=5 * 320)
    assert result == bytes([1, 0, 1])


def test_or_pairing_frame_count_matches_sample_count_at_partial_tail():
    sample_count = 480_321
    frames20 = (sample_count + 319) // 320
    mask = np.ones(frames20, dtype=np.uint8)
    result = combine_20ms_to_40ms(mask, sample_count)
    assert len(result) == (sample_count + 639) // 640


def test_short_whisper_is_not_removed_by_default_minimum_duration():
    cfg = VADConfig(positive_threshold=0.5, negative_threshold=0.35, min_silence_duration_ms=100, speech_padding_ms=0)
    probs = np.array([0.1, 0.8, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1], dtype=np.float32)
    mask = probabilities_to_mask(probs, cfg)
    assert mask[1] == 1


def test_hysteresis_does_not_break_on_intermediate_probability():
    cfg = VADConfig(speech_padding_ms=0, min_silence_duration_ms=100)
    probs = np.array([0.1, 0.8, 0.42, 0.42, 0.42, 0.8, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1], dtype=np.float32)
    mask = probabilities_to_mask(probs, cfg)
    assert mask[1:6].all()


def test_asr_vad_stream_handles_full_and_partial_30s_chunks():
    session = _FakeSession()
    vad = AsmrVAD(session, VADConfig(), feature_extractor=_FakeFeatures())
    # One complete 30s chunk plus a partial second chunk. The partial padded
    # logits must be clipped back to the real recording duration.
    audio = [np.zeros(160_000, dtype=np.float32) for _ in range(3)]
    audio.append(np.zeros(321, dtype=np.float32))
    result = vad.analyze_stream(audio)
    assert session.calls == 2
    assert result.sample_count == 480_321
    assert len(result.probabilities_20ms) == (480_321 + 319) // 320
    assert len(result.mask_40ms) == (480_321 + 639) // 640
    assert set(result.mask_40ms) == {1}


def test_speech_padding_does_not_cross_adjacent_speech_regions():
    cfg = VADConfig(
        positive_threshold=0.5,
        negative_threshold=0.35,
        min_silence_duration_ms=40,
        speech_padding_ms=200,
    )
    probs = np.array([0.1, 0.9, 0.1, 0.1, 0.1, 0.1, 0.9, 0.1, 0.1], dtype=np.float32)
    mask = probabilities_to_mask(probs, cfg)
    assert mask.shape == probs.shape
    assert set(mask.tolist()) <= {0, 1}
    assert mask[1] == 1 and mask[6] == 1
