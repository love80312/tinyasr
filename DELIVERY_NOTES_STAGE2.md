# TinyASR jpASMR 第二階段交付紀錄

## 分支基線

- Repository: `love80312/tinyasr`
- Branch: `jpASMR`
- Checked HEAD before preparing this stage: `f5c16e612fb5eb4bedcefc7d3043a71c815044be`
- The existing Stage 1 core files (`Cargo.toml`, `src/file.rs`, `src/ffi.rs`, `include/tinyasr.h`, `docs/EXTERNAL_VAD.md`) were compared by Git blob hash against that exact branch HEAD and match. They are intentionally excluded from this Stage 2 ZIP to avoid duplicate files.

## 交付目標

增加單一 Windows 離線 GUI 的 ASMR 轉錄應用層，串接已經存在於 `jpASMR` 的 TinyASR 外部 VAD 介面。本階段只新增應用層、文件及測試，不修改 GitHub。

## 本 ZIP 包含的新增檔案

- `app/main.py`
- `app/README.md`
- `app/asmr_engine/*.py`
- `docs/APP_ENGINE_STAGE2.md`
- `docs/MODEL_MANIFEST.md`
- `docs/BUILD_WINDOWS.md`
- `requirements-runtime.txt`
- `requirements-dev.txt`
- `tests/*.py`
- `scripts/Verify-ASMRModel.ps1`

## 驗證

- Python unit tests: `14 passed`.
- Python bytecode compilation: passed (`python -m compileall -q app`).
- Whisper log-mel: compared to the librosa/Whisper reference implementation in the development environment; maximum absolute error was below `6e-8` for the random test signal.
- FFmpeg MP3 pipe-decode smoke test: passed using the build container's FFmpeg; this is not a Windows binary test.
- Output collision policy: tested; existing TXT/SRT files are not overwritten.
- C and C++ header syntax: passed with GCC C11 and G++ C++17 (`-Wall -Wextra -Werror`).
- Rust compile and runtime: not run because `cargo` and `rustc` are unavailable in the current build container.
- Actual ONNX model inference: not run because `onnxruntime` and the 119MB ONNX file are not present in the current build container.
- Windows 10 end-to-end GUI run: not run.

## Known scope boundary

This stage is source-code integration, not the final portable EXE. Do not treat the current ZIP as runnable until the DLL, FFmpeg, ONNX model, TinyASR models, ONNX Runtime and Python runtime have been assembled and tested on Windows.
