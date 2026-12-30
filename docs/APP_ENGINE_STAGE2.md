# jpASMR 第二階段：Windows ASMR 轉錄引擎

## 本階段新增內容

- `app/asmr_engine/`：ASMR VAD、FFmpeg 串流解碼、TinyASR C API 橋接、逐字稿與字幕輸出。
- `app/main.py`：繁體中文 Tkinter 介面，支援加入檔案、資料夾批次、取消、輸出資料夾及 VAD 門檻調整。
- `requirements-runtime.txt`：只包含 NumPy 與 ONNX Runtime CPU。
- `tests/`：前處理、VAD mask、時間與輸出測試。

## 處理流程

1. FFmpeg 將輸入媒體解碼為 16kHz、單聲道、float32 PCM，透過 pipe 串流，不產生中間 WAV。
2. Whisper ASMR VAD 每次處理 30 秒音訊，輸出 1500 個 20ms logits；程式套用 sigmoid 與雙門檻 hysteresis，建立完整音檔的 VAD mask。
3. 每兩個 20ms 標記以 OR 合併為 TinyASR 需要的 40ms 標記。短促的正向標記不會因 AND 合併而消失。
4. FFmpeg 再解碼同一原始媒體一次，完整音訊連同 mask 送入 TinyASR；不裁切、不拼接語音片段。
5. TinyASR 內部仍使用原有 pause compression，但保留 source-frame map，將辨識詞的時間映回原始音訊時間軸。
6. 輸出 UTF-8 BOM TXT 與 SRT。若同名輸出已存在，使用 ` (2)`、` (3)` 等尾碼，不覆蓋先前結果。

## 資源限制

- ONNX Runtime：CPUExecutionProvider、intra-op 1 thread、inter-op 1 thread、sequential execution、停用 worker spinning。
- TinyASR：`tinyasr_set_threads(..., 1)`；辨識 beam 使用原始 TinyASR 預設值 4，避免先用 greedy decoding 犧牲辨識品質。
- FFmpeg：解碼與 filter threads 均限制為 1。
- GUI 程序設為 BELOW_NORMAL_PRIORITY_CLASS，僅降低排程優先權，不改變模型結果。
- 單執行緒限制的是平行度，不是硬性 CPU 百分比上限；單一邏輯處理器在推論期間仍可能接近滿載，但不會像多執行緒推論那樣同時佔滿多個邏輯處理器。Windows 的程序／整體 CPU 百分比顯示方式也可能不同。
- 未加入 PyTorch、torchaudio、Transformers、librosa、SciPy 或訓練套件作為 runtime dependency。

## Silero 相容模型說明

目前上游 TinyASR 的 `Models::load_file` 仍要求 ASR 與 Silero ONNX 兩個模型同時載入。此階段保留上游模型容器與 live-session API，不改成 `Option<Vad>`，以免為檔案辨識引入未驗證的 live-session 變更。

在本工具的檔案辨識流程中，`tinyasr_file_set_vad_mask` 會讓 `Transcription::heard_to` 優先讀取外部 mask，直接略過 Silero 推論。因此 Silero 檔案仍需隨程式帶入以符合現有載入 API，但 ASMR 檔案辨識不會執行 Silero VAD。

## VAD 初始參數

- 開始門檻：0.50
- 結束門檻：0.35
- 靜音合併：100ms
- 區間前後補償：200ms
- 最短語音時間：0ms（避免尚未驗證前就剔除短促耳語）

這些是測試起點，不是已證明最佳的 ASMR 門檻。請用實際日文耳語／氣音資料做 recall、false positive 和邊界偏移測試，不應只為了增加偵測數而任意降低門檻。

## 尚未完成／未驗證

- 尚未在 Windows 10 x64 上完成 Rust DLL 編譯與執行測試。
- 此環境沒有 `cargo`、`rustc` 與 `onnxruntime`；因此沒有宣稱 TinyASR DLL 或 ONNX 模型已完成端到端推論。
- Python 單元測試及 Whisper log-mel 前處理數值比對已完成；這不等於實際 ONNX 模型已經成功推論。
- 尚未封裝成免安裝 EXE。最終 portable bundle 仍需包含 Python runtime、NumPy、ONNX Runtime CPU DLL、TinyASR DLL、FFmpeg、模型檔與本程式。

本階段交付的是可測試的核心與 GUI 原始碼，不是可直接雙擊使用的最終成品。
