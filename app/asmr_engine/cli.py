from __future__ import annotations

import argparse
from pathlib import Path

from .config import EngineConfig, VADConfig
from .pipeline import AsmrTranscriptionEngine


def _progress(phase: str, current: int, total: int) -> None:
    if total > 0:
        percent = min(100.0, current / total * 100.0)
        print(f"[{percent:5.1f}%] {phase}")
    elif current:
        print(f"[{current}] {phase}")
    else:
        print(phase)


def main() -> int:
    parser = argparse.ArgumentParser(description="TinyASR + Japanese ASMR VAD offline transcription engine")
    parser.add_argument("input", type=Path, help="MP3/WAV/FLAC/M4A/MP4/MKV input file")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2], help="Portable application root")
    parser.add_argument("--output", type=Path, default=None, help="Output directory (default: input directory)")
    parser.add_argument("--threshold", type=float, default=0.50, help="Positive ASMR VAD threshold")
    parser.add_argument("--negative-threshold", type=float, default=0.35, help="Negative ASMR VAD hysteresis threshold")
    args = parser.parse_args()

    root = args.root.resolve()
    config = EngineConfig(
        ffmpeg_path=root / "runtime" / "ffmpeg.exe",
        tinyasr_dll_path=root / "runtime" / "tinyasr.dll",
        asr_model_gz_path=root / "models" / "ja.tzf.gz",
        silero_vad_gz_path=root / "models" / "silero_vad.onnx.gz",
        asmr_vad_onnx_path=root / "models" / "whisper_asmr_vad" / "model.onnx",
        work_dir=root / "cache",
        language="ja",
        beam=4,
        threads=1,
        decode_chunk_seconds=4,
        vad=VADConfig(
            positive_threshold=args.threshold,
            negative_threshold=args.negative_threshold,
        ),
    )
    try:
        with AsmrTranscriptionEngine(config, progress=_progress) as engine:
            result = engine.transcribe_file(args.input, args.output)
        print(f"TXT：{result.text_path}")
        print(f"SRT：{result.srt_path}")
        print(f"偵測語音：{result.detected_speech_seconds:.2f} 秒")
        print(f"辨識詞項：{result.recognized_word_count}")
        print(f"處理時間：{result.elapsed_seconds:.2f} 秒")
        return 0
    except (OSError, RuntimeError, ValueError, InterruptedError) as exc:
        print(f"錯誤：{exc}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
