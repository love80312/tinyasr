import numpy as np
import pytest

from asmr_engine.whisper_features import WhisperLogMel, build_whisper_mel_filters


def test_whisper_logmel_shape_and_finite_for_silence():
    features = WhisperLogMel()(np.zeros(480_000, dtype=np.float32))
    assert features.shape == (1, 80, 3000)
    assert features.dtype == np.float32
    assert np.isfinite(features).all()


def test_mel_filterbank_matches_librosa_slaney_reference():
    librosa = pytest.importorskip("librosa")
    ours = build_whisper_mel_filters()
    reference = librosa.filters.mel(
        sr=16_000,
        n_fft=400,
        n_mels=80,
        fmin=0.0,
        fmax=8_000.0,
        htk=False,
        norm="slaney",
        dtype=np.float64,
    )
    assert ours.shape == (80, 201)
    np.testing.assert_allclose(ours, reference, rtol=1e-10, atol=1e-12)


def test_whisper_logmel_matches_librosa_stft_reference():
    librosa = pytest.importorskip("librosa")
    rng = np.random.default_rng(42)
    audio = rng.normal(0.0, 0.02, size=480_000).astype(np.float32)

    features = WhisperLogMel()(audio)[0]
    spectrum = np.abs(
        librosa.stft(
            audio,
            n_fft=400,
            hop_length=160,
            win_length=400,
            window="hann",
            center=True,
            pad_mode="reflect",
        )
    ) ** 2
    mel = build_whisper_mel_filters() @ spectrum
    log_mel = np.log10(np.maximum(mel, 1e-10))[:, :-1]
    log_mel = np.maximum(log_mel, float(log_mel.max()) - 8.0)
    reference = ((log_mel + 4.0) / 4.0).astype(np.float32)
    np.testing.assert_allclose(features, reference, rtol=1e-5, atol=2e-6)
