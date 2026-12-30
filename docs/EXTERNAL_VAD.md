# External VAD input for file transcription

This change adds an external VAD-mask input to TinyASR's **file transcription** path. It does not change the live `Session` path or the model file format.

## Purpose

A domain-specific VAD (for example, the Japanese ASMR Whisper VAD) can make the speech/silence decision before TinyASR decodes the recording. When a mask is supplied, TinyASR bypasses its built-in Silero VAD for that file and uses the supplied flags instead.

The application passes the complete, uncut recording and does not pre-concatenate speech segments or reset the time origin. Every VAD flag refers to the original recording's 40 ms frame index. TinyASR's existing internal pause compression retains its source-frame map, so output word timestamps remain relative to the original file.

## Mask contract

- Input audio remains mono `f32`, 16 kHz, in `[-1, 1]`.
- The mask contains one flag per 40 ms frame (640 audio samples).
- `0` means non-speech; any nonzero byte / `true` means speech.
- The mask must cover the complete recording. Its required length is `ceil(audio_samples / 640)`.
- The mask is supplied once, before the first audio chunk is pushed.
- With a 20 ms VAD output, threshold each 20 ms frame first, then combine each adjacent pair using logical OR. OR favors recall: one positive 20 ms frame keeps the 40 ms TinyASR frame. Apply any desired onset/offset padding before this conversion.
- Do not pre-remove non-speech samples or concatenate speech segments in the application. Keep the full audio and its original time axis; TinyASR applies its existing mapped pause compression internally.

## Rust API

```rust
let mut transcription = tinyasr::Transcription::new(&models, "ja", 1)?;
transcription.set_external_vad_mask(mask_40ms)?;
transcription.push(&pcm_16khz_mono);
transcription.finish_checked()?;
for words in transcription {
    // Word.start / Word.end remain seconds from the original audio start.
}
```

Call `finish_checked()` when using an external mask. It verifies the complete frame count before marking the input as finished. The legacy `finish()` remains unchanged for callers using TinyASR's built-in Silero VAD.

## C API

Build the C API and Windows DLL with:

```bat
cargo build --release --features c-api
```

On Windows, the `cdylib` target is emitted as `target\release\tinyasr.dll`; the existing Rust and static-library outputs remain enabled.

```c
char err[512] = {0};
tinyasr_file *file = tinyasr_file_new(models, "ja", 1, err, sizeof err);
if (file == NULL) { /* inspect err */ }

/* flags: uint8_t array, one item per 40 ms frame; set before audio push */
if (!tinyasr_file_set_vad_mask(file, flags, flag_count, err, sizeof err)) {
    /* inspect err */
}

tinyasr_file_push(file, pcm, sample_count);
if (!tinyasr_file_finish_checked(file, err, sizeof err)) {
    /* mask length does not match the number of audio frames */
}

/* Drain tinyasr_file_next(file) until it returns NULL. */
```

The old `tinyasr_file_finish()` remains available for files that use the built-in Silero VAD. With an external mask, prefer `tinyasr_file_finish_checked()` so a short or oversized mask is reported explicitly.

## Not included in this core change

This interface does not run the Whisper ASMR ONNX model, decode MP3/M4A/video containers, provide a Windows GUI, or choose the ASMR VAD thresholds. Those belong in the Windows application layer. This core change only makes it possible for that application to pass the resulting full-recording mask into TinyASR without losing source timestamps.
