# Windows 開發／建置說明（第二階段）

> 本文件用於開發環境驗證。此 ZIP 尚未包含已編譯的 Windows EXE 或 DLL。

## 建置 TinyASR DLL

在 Windows x64 開發環境安裝 Rust stable（Rust 1.85 或更新版本，支援 Edition 2024），並具備 MSVC C/C++ Build Tools，於專案根目錄執行：

```bat
cargo build --release --features c-api
```

預期輸出：

```text
target\release\tinyasr.dll
```

將 DLL 複製到 portable 目錄的 `runtime\tinyasr.dll`。原有 `rlib` 與 `staticlib` 輸出仍保留。

## 開發模式執行 Python GUI

建議使用 64 位元 CPython 3.11 或 3.12 建立隔離環境；runtime 只安裝必要套件：

```bat
python -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
python -m pip install -r requirements-runtime.txt
python app\main.py
```

執行前，請依 `MODEL_MANIFEST.md` 準備模型與以下檔案：

```text
runtime\ffmpeg.exe
runtime\tinyasr.dll
models\ja.tzf.gz
models\silero_vad.onnx.gz
models\whisper_asmr_vad\model.onnx
```

若使用的 FFmpeg 編譯版需要其他 DLL，請一併放在 `runtime` 資料夾或該編譯版要求的位置。GUI 會從程式根目錄尋找這些檔案。

## Python 測試

```bat
python -m pip install -r requirements-dev.txt
set PYTHONPATH=app
python -m pytest -q
python -m compileall -q app
```

`librosa` 僅供測試時與 Whisper 特徵前處理做數值比對，不是 runtime dependency。

## 最終免安裝封裝尚待完成

正式 portable 發布必須將 GUI、64 位元 Python runtime、NumPy、ONNX Runtime CPU 與必要 DLL、TinyASR DLL、FFmpeg 及模型一併封裝，並在乾淨 Windows 10 x64 環境做啟動、模型載入、單檔辨識、批次、取消、輸出與記憶體測試。不能把「Python GUI 可執行」誤稱為「免安裝 EXE 已完成」。
