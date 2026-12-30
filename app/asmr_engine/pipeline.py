from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import numpy as np

from .asmr_vad import AsmrVAD, VADResult
from .audio import FFmpegAudioDecoder
from .config import EngineConfig
from .model_cache import ensure_uncompressed_gzip
from .output import render_srt, render_txt, write_text_atomic
from .tinyasr_bridge import TinyASRBridge

ProgressCallback = Callable[[str, int, int], None]


@dataclass(frozen=True)
class TranscriptionResult:
    source_path: Path
    text_path: Path
    srt_path: Path
    sample_count: int
    detected_speech_seconds: float
    recognized_word_count: int
    elapsed_seconds: float


class AsmrTranscriptionEngine:
    """Two-pass offline ASMR transcription backend.

    Pass 1: FFmpeg decodes the original media to 16kHz mono float32; Whisper
    ASMR VAD builds a complete 40ms mask with source-relative frame indices.
    Pass 2: FFmpeg decodes the same original media again; TinyASR receives the
    *full* audio plus the mask, preserving the original time axis.
    """

    def __init__(self, config: EngineConfig, progress: ProgressCallback | None = None):
        config.validate()
        self.config = config
        self.progress = progress
        self._closed = False
        self.config.work_dir.mkdir(parents=True, exist_ok=True)
        cache_dir = self.config.work_dir / "model_cache"
        self._asr_model = ensure_uncompressed_gzip(self.config.asr_model_gz_path, cache_dir)
        self._silero_model = ensure_uncompressed_gzip(self.config.silero_vad_gz_path, cache_dir)
        self.decoder = FFmpegAudioDecoder(config.ffmpeg_path, config.decode_chunk_seconds)
        self.vad = AsmrVAD.from_onnx(config.asmr_vad_onnx_path, config.vad)
        try:
            # TinyASR's current model loader still requires its Silero ONNX file
            # for compatibility with the existing live-session API. In this
            # file-transcription path the complete external mask takes priority,
            # so Silero inference itself is bypassed.
            self.tinyasr = TinyASRBridge(
                config.tinyasr_dll_path,
                self._asr_model,
                self._silero_model,
                language=config.language,
                beam=config.beam,
            )
        except BaseException:
            self.vad.close()
            raise

    def _notify(self, phase: str, current: int = 0, total: int = 0) -> None:
        if self.progress is not None:
            self.progress(phase, int(current), int(total))

    @staticmethod
    def _check_cancel(cancel_event: threading.Event | None) -> None:
        if cancel_event is not None and cancel_event.is_set():
            raise InterruptedError("作業已取消")

    def transcribe_file(
        self,
        source_path: str | Path,
        output_dir: str | Path | None = None,
        cancel_event: threading.Event | None = None,
    ) -> TranscriptionResult:
        if self._closed:
            raise RuntimeError("辨識引擎已關閉")
        source = Path(source_path)
        if not source.is_file():
            raise FileNotFoundError(f"找不到輸入檔案：{source}")
        destination = Path(output_dir) if output_dir is not None else source.parent
        destination.mkdir(parents=True, exist_ok=True)
        start_time = time.perf_counter()

        self._notify("第一階段：分析日文耳語與語音區間", 0, 0)
        vad_result = self.vad.analyze_stream(
            self.decoder.iter_samples(source),
            progress=lambda window, samples: self._notify("ASMR VAD 推論", window, 0),
            cancel_event=cancel_event,
        )
        self._check_cancel(cancel_event)

        speech_frames = sum(1 for value in vad_result.mask_40ms if value)
        speech_seconds = speech_frames * 0.04
        if speech_frames == 0:
            raise RuntimeError(
                "ASMR VAD 沒有偵測到語音，因此未送入 TinyASR。\n"
                "這不代表音檔沒有耳語；可能需要用實際 ASMR 樣本校準 VAD 門檻。"
            )

        self._notify("第二階段：TinyASR 日文逐字辨識", 0, vad_result.sample_count)
        words: list[dict] = []
        with self.tinyasr.new_file() as file_job:
            # The complete mask is supplied before any PCM samples are pushed.
            file_job.set_vad_mask(vad_result.mask_40ms)
            pushed = 0
            for pcm in self.decoder.iter_samples(source):
                self._check_cancel(cancel_event)
                file_job.push(pcm)
                pushed += int(pcm.size)
                words.extend(file_job.drain())
                self._notify("TinyASR 辨識音訊", pushed, vad_result.sample_count)
            if pushed != vad_result.sample_count:
                raise RuntimeError(
                    f"兩次音訊解碼長度不同：VAD={vad_result.sample_count} samples，ASR={pushed} samples"
                )
            file_job.finish_checked()
            words.extend(file_job.drain())

        self._check_cancel(cancel_event)
        output_stem = self._available_output_stem(source.stem, destination)
        text_path = destination / f"{output_stem}.txt"
        srt_path = destination / f"{output_stem}.srt"
        text_content = render_txt(words, self.config.language)
        srt_content = render_srt(words, self.config.language)
        write_text_atomic(text_path, text_content)
        write_text_atomic(srt_path, srt_content)
        elapsed = time.perf_counter() - start_time
        self._notify("完成", vad_result.sample_count, vad_result.sample_count)
        return TranscriptionResult(
            source_path=source,
            text_path=text_path,
            srt_path=srt_path,
            sample_count=vad_result.sample_count,
            detected_speech_seconds=speech_seconds,
            recognized_word_count=len(words),
            elapsed_seconds=elapsed,
        )

    @staticmethod
    def _available_output_stem(source_stem: str, destination: Path) -> str:
        """Never overwrite an earlier TXT/SRT pair, including same-name batch inputs."""
        candidate = source_stem
        index = 2
        while (destination / f"{candidate}.txt").exists() or (destination / f"{candidate}.srt").exists():
            candidate = f"{source_stem} ({index})"
            index += 1
        return candidate

    def close(self) -> None:
        if not self._closed:
            try:
                self.tinyasr.close()
            finally:
                self.vad.close()
                self._closed = True

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()
