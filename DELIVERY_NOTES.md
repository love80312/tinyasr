# TinyASR jpASMR — external VAD core integration (stage 1)

## Baseline

- Repository: `love80312/tinyasr`
- Branch: `jpASMR`
- Base commit: `c2e03f26442ab2e4b9e14c3919a85eede2f86d84`
- Base commit message: `Update README.md: Zipformer mention`
- Base commit time: `2026-12-29 14:22:19 UTC`
- The branch was at the same commit as the upstream baseline when inspected.

## Included paths

- `Cargo.toml` — add a `cdylib` output while retaining the existing `rlib` and `staticlib` outputs, so a Windows GUI host can load `tinyasr.dll`.
- `src/file.rs` — add a full-recording external VAD mask to file transcription, bypass the internal Silero decisions for that file, validate frame counts, and keep absolute source-frame indexing through the sliding window.
- `src/ffi.rs` — expose `tinyasr_file_set_vad_mask` and `tinyasr_file_finish_checked` through the C ABI.
- `include/tinyasr.h` — declare and document the new C ABI functions and 40 ms mask contract.
- `docs/EXTERNAL_VAD.md` — describe the Rust/C usage and the 20 ms to 40 ms OR mapping requirement.

## Behaviour

- The caller supplies one flag per 40 ms frame of the original 16 kHz mono recording.
- The complete mask is set before the first audio push.
- The ASMR VAD model's 20 ms frame outputs must be thresholded and combined in adjacent pairs using logical OR.
- The mask replaces Silero VAD only for this `Transcription`; live sessions and existing callers remain on their original path.
- The complete audio is still streamed to TinyASR. The host must not pre-concatenate speech regions or reset timestamps. TinyASR's existing internal pause compression retains the original frame map.
- `finish_checked` / `tinyasr_file_finish_checked` verifies `ceil(total_samples / 640)` mask flags before finalizing.

## Verification performed

- C header syntax smoke test passed with GCC (`-std=c11 -Wall -Wextra -Werror`).
- C++ header syntax smoke test passed with G++ (`-std=c++17 -Wall -Wextra -Werror`).
- Static source checks passed for the new Rust API, C ABI declarations/implementations, absolute frame indexing, bypass path, and frame-count validation.
- The Rust unit tests were added in `src/file.rs` for absolute indexing and defensive missing-tail handling.

## Verification not performed

This environment does not have `cargo`, `rustc`, or `rustfmt`, and outbound DNS access is unavailable, so `cargo fmt`, `cargo test`, and a Windows build could not be run here. Do not treat this package as a compiled or runtime-verified Windows build until those checks pass in a Rust toolchain.

## Not yet included

This is the TinyASR core interface stage, not the complete user-facing application. It does not yet contain the Whisper ASMR ONNX inference runner, audio-container decoding, Windows GUI, batch queue, or TXT/SRT writer. Those components will consume the external-mask API introduced here.
