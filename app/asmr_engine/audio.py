from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path
from typing import Iterator

import numpy as np


class FFmpegAudioDecoder:
    """Decode an input media file to streaming mono 16kHz float32 samples.

    No temporary WAV is created. The original file is decoded directly to a
    pipe on each of the two passes (ASMR VAD first, TinyASR second).
    """

    def __init__(self, ffmpeg_path: str | Path, read_seconds: int = 4):
        self.ffmpeg_path = Path(ffmpeg_path)
        self.read_seconds = max(1, min(int(read_seconds), 10))
        if not self.ffmpeg_path.is_file():
            raise FileNotFoundError(f"找不到 FFmpeg：{self.ffmpeg_path}")

    def iter_samples(self, media_path: str | Path) -> Iterator[np.ndarray]:
        source = Path(media_path)
        if not source.is_file():
            raise FileNotFoundError(f"找不到音訊或影片檔：{source}")

        command = [
            str(self.ffmpeg_path),
            "-hide_banner",
            "-nostdin",
            "-loglevel",
            "error",
            "-threads",
            "1",
            "-filter_threads",
            "1",
            "-i",
            str(source),
            "-map",
            "0:a:0",
            "-vn",
            "-sn",
            "-dn",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-threads",
            "1",
            "-c:a",
            "pcm_f32le",
            "-f",
            "f32le",
            "pipe:1",
        ]

        with tempfile.TemporaryFile(mode="w+b") as stderr_file:
            try:
                process = subprocess.Popen(
                    command,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=stderr_file,
                    bufsize=0,
                )
            except OSError as exc:
                raise RuntimeError(f"無法啟動 FFmpeg：{exc}") from exc

            assert process.stdout is not None
            pending = bytearray()
            read_size = self.read_seconds * 16_000 * 4
            try:
                while True:
                    raw = process.stdout.read(read_size)
                    if not raw:
                        break
                    pending.extend(raw)
                    usable = len(pending) - (len(pending) % 4)
                    if usable:
                        # Copy before mutating the bytearray; yielded arrays stay
                        # valid after the next read.
                        samples = np.frombuffer(memoryview(pending)[:usable], dtype="<f4").copy()
                        del pending[:usable]
                        if samples.size:
                            yield samples
                process.stdout.close()
                return_code = process.wait()
                if pending:
                    raise RuntimeError("FFmpeg 輸出長度不是完整的 float32 樣本")
                if return_code != 0:
                    stderr_file.seek(0)
                    detail = stderr_file.read().decode("utf-8", errors="replace").strip()
                    raise RuntimeError(detail or f"FFmpeg 結束碼：{return_code}")
            except BaseException:
                if process.poll() is None:
                    process.kill()
                process.wait()
                raise
