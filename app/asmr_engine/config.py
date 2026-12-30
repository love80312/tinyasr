from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class VADConfig:
    """Whisper ASMR VAD post-processing defaults.

    The positive threshold follows the reference implementation's default.
    The negative threshold provides hysteresis. Minimum speech duration is
    deliberately zero at this stage so short whispered syllables are not
    removed by a duration filter before we have benchmark ground truth.
    """

    positive_threshold: float = 0.50
    negative_threshold: float = 0.35
    min_silence_duration_ms: int = 100
    speech_padding_ms: int = 200
    min_speech_duration_ms: int = 0

    def validate(self) -> None:
        if not (0.0 < self.negative_threshold < self.positive_threshold < 1.0):
            raise ValueError("VAD thresholds must satisfy 0 < negative < positive < 1")
        if self.min_silence_duration_ms < 0:
            raise ValueError("min_silence_duration_ms cannot be negative")
        if self.speech_padding_ms < 0:
            raise ValueError("speech_padding_ms cannot be negative")
        if self.min_speech_duration_ms < 0:
            raise ValueError("min_speech_duration_ms cannot be negative")


@dataclass(frozen=True)
class EngineConfig:
    ffmpeg_path: Path
    tinyasr_dll_path: Path
    asr_model_gz_path: Path
    silero_vad_gz_path: Path
    asmr_vad_onnx_path: Path
    work_dir: Path
    language: str = "ja"
    beam: int = 4
    threads: int = 1
    decode_chunk_seconds: int = 4
    vad: VADConfig = VADConfig()

    def validate(self) -> None:
        required_files = {
            "FFmpeg": self.ffmpeg_path,
            "TinyASR DLL": self.tinyasr_dll_path,
            "TinyASR Japanese model": self.asr_model_gz_path,
            "TinyASR Silero compatibility model": self.silero_vad_gz_path,
            "Whisper ASMR VAD ONNX model": self.asmr_vad_onnx_path,
        }
        missing = [f"{label}: {path}" for label, path in required_files.items() if not path.is_file()]
        if missing:
            raise FileNotFoundError("必要檔案不存在：\n" + "\n".join(missing))
        if self.language != "ja":
            raise ValueError("目前第一版只支援日文辨識（ja）")
        if self.beam < 1:
            raise ValueError("beam must be >= 1")
        if self.threads != 1:
            raise ValueError("此版本為低負載設定，TinyASR 執行緒數固定為 1")
        if self.decode_chunk_seconds < 1 or self.decode_chunk_seconds > 10:
            raise ValueError("decode_chunk_seconds must be between 1 and 10")
        self.vad.validate()
