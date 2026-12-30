# TinyASR 日文 ASMR GUI（第二階段原始碼）

這是整合中的應用程式原始碼，提供繁體中文 GUI 與單檔／批次處理流程。它不是已封裝的 Windows EXE。

開發模式執行方式、模型目錄與 DLL 建置方式請看：

- `../docs/BUILD_WINDOWS.md`
- `../docs/APP_ENGINE_STAGE2.md`
- `../docs/MODEL_MANIFEST.md`

Runtime 僅使用 NumPy 和 ONNX Runtime CPU；FFmpeg 與 TinyASR C API 由本機 `runtime` 目錄載入。正式 portable 發布時不應要求使用者安裝 Python 或套件。
