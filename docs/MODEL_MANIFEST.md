# jpASMR 模型來源與版本

## ASMR VAD

- Repository: <https://huggingface.co/TransWithAI/Whisper-Vad-EncDec-ASMR-onnx>
- Pinned revision: `6963d4305de71a565ef84ecce4e14982b27371d4`
- ONNX file: `model.onnx`
- SHA-256: `cd47513515766d57f740e3094440dbbca9ab87e026b9cf21540d7ad588c0e047`
- File size: 119,137,398 bytes
- Metadata: `model_metadata.json`
- License shown by the model repository: MIT

The application currently validates the ONNX tensor shapes directly and does not require the metadata JSON at runtime. Keep the metadata file with the model bundle for traceability and future validation.

## TinyASR Japanese model and Silero compatibility model

Use the exact fork baseline commit so the ASR model and C API are from the same source revision:

- Repository: <https://github.com/love80312/tinyasr/tree/jpASMR>
- Branch HEAD checked for this delivery: `f5c16e612fb5eb4bedcefc7d3043a71c815044be` (contains the external VAD core stage).
- Upstream model/source baseline: `c2e03f26442ab2e4b9e14c3919a85eede2f86d84`.
- Japanese model: `models/ja.tzf.gz`
- Silero compatibility model: `models/silero_vad.onnx.gz`

The ASMR file path provides its own VAD mask. Silero is retained only because the current TinyASR model loader requires it for API compatibility; the external-mask path bypasses Silero inference.

## Suggested portable folder layout

```text
TinyASR-ASMR/
├─ TinyASR-ASMR.exe          # final packaged GUI (not included in this source stage)
├─ runtime/
│  ├─ tinyasr.dll            # build from this branch with --features c-api
│  ├─ ffmpeg.exe             # plus any DLLs required by that FFmpeg build
│  └─ ...                    # ONNX Runtime provider DLLs / packaged runtime files
├─ models/
│  ├─ ja.tzf.gz
│  ├─ silero_vad.onnx.gz
│  └─ whisper_asmr_vad/
│     ├─ model.onnx
│     └─ model_metadata.json
├─ cache/                    # app-local expanded model cache
└─ output/                   # optional user-selected output folder
```

The final packaged application should keep its cache beside the executable, not under the Windows user profile.
