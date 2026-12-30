from __future__ import annotations

import math
import os
from dataclasses import dataclass
from typing import Callable, Iterable, Optional

# Set common numerical-library thread limits before importing NumPy where
# possible. ONNX Runtime is also explicitly configured for one CPU thread.
# Force one numerical-library worker for this process; setdefault would leave a
# pre-existing machine-wide value such as OPENBLAS_NUM_THREADS=16 untouched.
for _thread_env in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ[_thread_env] = "1"

import numpy as np

from .config import VADConfig
from .whisper_features import CHUNK_SAMPLES, HOP_LENGTH, SAMPLE_RATE, WhisperLogMel

FRAME_SAMPLES_20MS = SAMPLE_RATE // 50
FRAMES_PER_CHUNK = 1500


@dataclass(frozen=True)
class VADResult:
    sample_count: int
    probabilities_20ms: np.ndarray
    mask_20ms: np.ndarray
    mask_40ms: bytes

    @property
    def frame_count_40ms(self) -> int:
        return len(self.mask_40ms)


def sigmoid_logits(logits: np.ndarray) -> np.ndarray:
    """Numerically stable sigmoid, returning float32 probabilities."""
    x = np.asarray(logits, dtype=np.float32)
    out = np.empty_like(x)
    positive = x >= 0
    out[positive] = 1.0 / (1.0 + np.exp(-x[positive]))
    exp_x = np.exp(x[~positive])
    out[~positive] = exp_x / (1.0 + exp_x)
    return out


def probabilities_to_mask(probabilities: np.ndarray, config: VADConfig) -> np.ndarray:
    """Convert 20ms probabilities to a padded hysteresis mask.

    Short detections are retained by default (min_speech_duration_ms=0).
    The minimum-silence rule uses a dual threshold so probability dips do not
    split a continuous whisper into many tiny fragments.
    """
    config.validate()
    probs = np.asarray(probabilities, dtype=np.float32).reshape(-1)
    if probs.size == 0:
        return np.zeros(0, dtype=np.uint8)
    if not np.isfinite(probs).all():
        raise ValueError("VAD probabilities contain NaN or infinity")

    silence_frames = max(1, int(config.min_silence_duration_ms / 20))
    min_speech_frames = int(math.ceil(config.min_speech_duration_ms / 20))
    pad_frames = int(config.speech_padding_ms / 20)

    segments: list[tuple[int, int]] = []
    active = False
    start = 0
    pending_end: Optional[int] = None

    for i, probability in enumerate(probs):
        if not active:
            if probability >= config.positive_threshold:
                active = True
                start = i
                pending_end = None
            continue

        if probability < config.negative_threshold:
            if pending_end is None:
                pending_end = i
            # Match the reference implementation's hysteresis timing: close
            # at the first low frame only after the configured silence span.
            if i - pending_end >= silence_frames:
                end = pending_end
                if end - start >= min_speech_frames:
                    segments.append((start, end))
                active = False
                pending_end = None
        elif probability >= config.positive_threshold and pending_end is not None:
            pending_end = None

    if active:
        end = probs.size
        if end - start >= min_speech_frames:
            segments.append((start, end))

    mask = np.zeros(probs.size, dtype=np.uint8)
    previous_end = 0
    for index, (start, end) in enumerate(segments):
        padded_start = max(previous_end, start - pad_frames)
        next_start = segments[index + 1][0] if index + 1 < len(segments) else probs.size
        padded_end = min(next_start, end + pad_frames)
        if padded_end > padded_start:
            mask[padded_start:padded_end] = 1
        previous_end = padded_end
    return mask


def combine_20ms_to_40ms(mask_20ms: np.ndarray, sample_count: int) -> bytes:
    """OR adjacent 20ms flags and return exactly ceil(samples / 640) bytes."""
    mask = np.asarray(mask_20ms, dtype=np.uint8).reshape(-1)
    if sample_count < 0:
        raise ValueError("sample_count cannot be negative")
    expected_20ms = (sample_count + FRAME_SAMPLES_20MS - 1) // FRAME_SAMPLES_20MS
    expected_40ms = (sample_count + 639) // 640
    if len(mask) < expected_20ms:
        raise ValueError(f"20ms mask too short: got {len(mask)}, expected {expected_20ms}")
    if len(mask) > expected_20ms:
        mask = mask[:expected_20ms]
    pair_count = expected_40ms
    result = bytearray(pair_count)
    for i in range(pair_count):
        left = int(mask[i * 2]) if i * 2 < len(mask) else 0
        right = int(mask[i * 2 + 1]) if i * 2 + 1 < len(mask) else 0
        result[i] = 1 if (left != 0 or right != 0) else 0
    return bytes(result)


class AsmrVAD:
    """CPU-only Whisper ASMR VAD runner with explicit single-thread limits."""

    def __init__(self, session, config: VADConfig | None = None, feature_extractor: WhisperLogMel | None = None):
        self.config = config or VADConfig()
        self.config.validate()
        self.session = session
        self.feature_extractor = feature_extractor or WhisperLogMel()

        inputs = session.get_inputs()
        outputs = session.get_outputs()
        if len(inputs) != 1 or len(outputs) < 1:
            raise RuntimeError("ASMR VAD ONNX model must expose one input and at least one output")
        self.input_name = inputs[0].name
        self.output_name = outputs[0].name
        self._validate_shape(inputs[0].shape, outputs[0].shape)

    @staticmethod
    def _validate_shape(input_shape, output_shape) -> None:
        expected_input = [1, 80, 3000]
        expected_output = [1, 1500]
        for got, expected, label in ((input_shape, expected_input, "input"), (output_shape, expected_output, "output")):
            if len(got) != len(expected):
                raise RuntimeError(f"ASMR VAD {label} rank mismatch: {got}")
            for actual, required in zip(got, expected):
                if isinstance(actual, int) and actual > 0 and actual != required:
                    raise RuntimeError(f"ASMR VAD {label} shape mismatch: got {got}, expected {expected}")

    @classmethod
    def from_onnx(cls, model_path: str | Path, config: VADConfig | None = None) -> "AsmrVAD":
        try:
            import onnxruntime as ort
        except ImportError as exc:
            raise RuntimeError(
                "缺少 ONNX Runtime CPU 執行環境。正式封裝會隨程式提供，不需要安裝 PyTorch。"
            ) from exc

        options = ort.SessionOptions()
        options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        options.intra_op_num_threads = 1
        options.inter_op_num_threads = 1
        options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        options.log_severity_level = 3
        options.enable_cpu_mem_arena = True
        options.enable_mem_pattern = True
        # Do not keep worker threads spinning between inference calls.
        options.add_session_config_entry("session.intra_op.allow_spinning", "0")
        options.add_session_config_entry("session.inter_op.allow_spinning", "0")

        session = ort.InferenceSession(
            str(model_path),
            sess_options=options,
            providers=["CPUExecutionProvider"],
        )
        active = session.get_providers()
        if active != ["CPUExecutionProvider"]:
            raise RuntimeError(f"ASMR VAD provider mismatch; expected CPU only, got {active}")
        return cls(session, config)

    def infer_30s(self, samples: np.ndarray) -> np.ndarray:
        features = self.feature_extractor(samples)
        output = self.session.run([self.output_name], {self.input_name: features})[0]
        logits = np.asarray(output, dtype=np.float32)
        if logits.shape != (1, FRAMES_PER_CHUNK):
            raise RuntimeError(f"ASMR VAD output shape mismatch: {logits.shape}")
        probabilities = sigmoid_logits(logits[0])
        if probabilities.shape != (FRAMES_PER_CHUNK,):
            raise RuntimeError("ASMR VAD returned an unexpected frame count")
        return probabilities

    def analyze_stream(
        self,
        audio_chunks: Iterable[np.ndarray],
        progress: Callable[[int, int], None] | None = None,
        cancel_event=None,
    ) -> VADResult:
        """First pass: consume decoded 16kHz mono float32 chunks and build the full-recording VAD mask."""
        buffered = np.empty(0, dtype=np.float32)
        probability_parts: list[np.ndarray] = []
        sample_count = 0
        completed_windows = 0

        for incoming in audio_chunks:
            if cancel_event is not None and cancel_event.is_set():
                raise InterruptedError("作業已取消")
            chunk = np.asarray(incoming, dtype=np.float32).reshape(-1)
            if not chunk.size:
                continue
            if not np.isfinite(chunk).all():
                raise ValueError("解碼音訊含有 NaN 或 infinity")
            sample_count += int(chunk.size)
            if buffered.size:
                buffered = np.concatenate((buffered, chunk))
            else:
                buffered = chunk.copy()

            while buffered.size >= CHUNK_SAMPLES:
                window = buffered[:CHUNK_SAMPLES]
                probability_parts.append(self.infer_30s(window))
                buffered = buffered[CHUNK_SAMPLES:].copy()
                completed_windows += 1
                if progress is not None:
                    progress(completed_windows, sample_count)
                if cancel_event is not None and cancel_event.is_set():
                    raise InterruptedError("作業已取消")

        if buffered.size:
            final_probs = self.infer_30s(buffered)
            keep = (buffered.size + FRAME_SAMPLES_20MS - 1) // FRAME_SAMPLES_20MS
            probability_parts.append(final_probs[:keep])
            completed_windows += 1
            if progress is not None:
                progress(completed_windows, sample_count)

        if sample_count == 0:
            raise ValueError("音訊檔沒有可辨識的音軌或內容為空")

        probabilities = np.concatenate(probability_parts).astype(np.float32, copy=False)
        expected_20ms = (sample_count + FRAME_SAMPLES_20MS - 1) // FRAME_SAMPLES_20MS
        probabilities = probabilities[:expected_20ms]
        if len(probabilities) != expected_20ms:
            raise RuntimeError(
                f"ASMR VAD frame count mismatch: got {len(probabilities)}, expected {expected_20ms}"
            )
        mask_20ms = probabilities_to_mask(probabilities, self.config)
        mask_40ms = combine_20ms_to_40ms(mask_20ms, sample_count)
        expected_40ms = (sample_count + 639) // 640
        if len(mask_40ms) != expected_40ms:
            raise RuntimeError("internal 20ms-to-40ms VAD mask conversion failed")
        return VADResult(sample_count, probabilities, mask_20ms, mask_40ms)


    def close(self) -> None:
        """Release the ONNX Runtime session and its model memory."""
        self.session = None


def load_onnx_runtime_model(model_path: str | Path, config: VADConfig | None = None) -> AsmrVAD:
    return AsmrVAD.from_onnx(model_path, config)
