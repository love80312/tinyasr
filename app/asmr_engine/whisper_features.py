from __future__ import annotations

import numpy as np

SAMPLE_RATE = 16_000
CHUNK_SECONDS = 30
CHUNK_SAMPLES = SAMPLE_RATE * CHUNK_SECONDS
N_FFT = 400
HOP_LENGTH = 160
N_MELS = 80
N_FREQS = N_FFT // 2 + 1
N_FRAMES = CHUNK_SAMPLES // HOP_LENGTH


def _hz_to_mel_slaney(freq: np.ndarray) -> np.ndarray:
    """Hugging Face / librosa Slaney mel conversion."""
    freq = np.asarray(freq, dtype=np.float64)
    min_log_hz = 1000.0
    min_log_mel = 15.0
    logstep = 27.0 / np.log(6.4)
    mels = 3.0 * freq / 200.0
    mask = freq >= min_log_hz
    if np.any(mask):
        mels[mask] = min_log_mel + np.log(freq[mask] / min_log_hz) * logstep
    return mels


def _mel_to_hz_slaney(mels: np.ndarray) -> np.ndarray:
    mels = np.asarray(mels, dtype=np.float64)
    min_log_hz = 1000.0
    min_log_mel = 15.0
    logstep = np.log(6.4) / 27.0
    freq = 200.0 * mels / 3.0
    mask = mels >= min_log_mel
    if np.any(mask):
        freq[mask] = min_log_hz * np.exp(logstep * (mels[mask] - min_log_mel))
    return freq


def build_whisper_mel_filters() -> np.ndarray:
    """Return Slaney-normalized Whisper filters with shape (80, 201)."""
    mel_min = _hz_to_mel_slaney(np.array([0.0], dtype=np.float64))[0]
    mel_max = _hz_to_mel_slaney(np.array([SAMPLE_RATE / 2], dtype=np.float64))[0]
    mel_points = np.linspace(mel_min, mel_max, N_MELS + 2, dtype=np.float64)
    filter_hz = _mel_to_hz_slaney(mel_points)
    fft_hz = np.linspace(0.0, SAMPLE_RATE // 2, N_FREQS, dtype=np.float64)

    filter_diff = np.diff(filter_hz)
    slopes = filter_hz[None, :] - fft_hz[:, None]
    down_slopes = -slopes[:, :-2] / filter_diff[:-1]
    up_slopes = slopes[:, 2:] / filter_diff[1:]
    filters = np.maximum(0.0, np.minimum(down_slopes, up_slopes))
    area_norm = 2.0 / (filter_hz[2 : N_MELS + 2] - filter_hz[:N_MELS])
    filters *= area_norm[None, :]
    # WhisperFeatureExtractor stores filters as (frequency, mel); this module
    # stores them transposed for an explicit (mel, frequency) matrix product.
    return np.ascontiguousarray(filters.T, dtype=np.float64)


class WhisperLogMel:
    """Whisper-compatible 30s / 80-mel feature extractor using NumPy only.

    It mirrors the Hugging Face CPU path: periodic Hann, center reflection
    padding, power spectrogram, Slaney mel filters, log10 floor, 8-log dynamic
    range clipping, then (x + 4) / 4. No audio normalization is applied.
    """

    def __init__(self) -> None:
        self._window = np.hanning(N_FFT + 1)[:-1].astype(np.float64)
        self._filters = build_whisper_mel_filters()

    def __call__(self, audio: np.ndarray) -> np.ndarray:
        samples = np.asarray(audio, dtype=np.float32)
        if samples.ndim != 1:
            raise ValueError("Whisper ASMR VAD requires mono audio (1-D float32)")
        if samples.size == 0:
            raise ValueError("audio chunk is empty")
        if samples.size > CHUNK_SAMPLES:
            raise ValueError(f"audio chunk exceeds {CHUNK_SECONDS} seconds")

        if samples.size < CHUNK_SAMPLES:
            padded = np.zeros(CHUNK_SAMPLES, dtype=np.float32)
            padded[: samples.size] = samples
            samples = padded

        # The reference extractor first pads/truncates to 30s, then its STFT
        # reflect-pads 200 samples at both ends, producing 3001 frames; the
        # final frame is removed to obtain the required 3000-frame tensor.
        wave = samples.astype(np.float64, copy=False)
        wave = np.pad(wave, (N_FFT // 2, N_FFT // 2), mode="reflect")
        frames = np.lib.stride_tricks.sliding_window_view(wave, N_FFT)[::HOP_LENGTH]
        if frames.shape != (N_FRAMES + 1, N_FFT):
            raise RuntimeError(f"internal STFT frame mismatch: {frames.shape}")

        spectrum = np.fft.rfft(frames * self._window[None, :], n=N_FFT, axis=1)
        power = np.abs(spectrum) ** 2
        mel = self._filters @ power.T
        mel = np.maximum(mel, 1e-10)
        log_mel = np.log10(mel)[:, :-1]
        peak = float(np.max(log_mel))
        log_mel = np.maximum(log_mel, peak - 8.0)
        features = ((log_mel + 4.0) / 4.0).astype(np.float32, copy=False)
        features = np.ascontiguousarray(features[None, :, :])
        if features.shape != (1, N_MELS, N_FRAMES):
            raise RuntimeError(f"invalid Whisper feature tensor shape: {features.shape}")
        if not np.isfinite(features).all():
            raise RuntimeError("Whisper feature tensor contains NaN or infinity")
        return features
