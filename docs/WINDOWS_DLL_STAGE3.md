# jpASMR 第三階段：Windows x64 DLL 建置與驗證

## 目的

本階段先在 GitHub-hosted Windows x64 / MSVC 環境編譯並驗證 `tinyasr.dll`，不直接跳到最終 EXE 封裝。這能先確認 Stage1 的 Rust 外部 VAD C API 在 Windows 實際可編譯、可載入，且 ABI 符號符合 Stage2 Python bridge 的要求。

## 新增檔案

- `.github/workflows/tinyasr-windows-dll.yml`：僅支援手動觸發，限定 `jpASMR` 分支，執行 Rust 測試、DLL 編譯、Python 測試及 DLL 匯出符號驗證。
- `scripts/Verify-TinyASRDll.py`：檢查 PE x64 架構；在 Windows 上載入 DLL、呼叫 `tinyasr_version()`，並確認外部 VAD 所需 C API 匯出。

## 啟用手動工作流程的必要條件

此 repository 的預設分支是 `main`。GitHub 官方規則要求 `workflow_dispatch` 工作流程檔必須存在於預設分支，才會出現可手動執行的工作流程。因而：

1. 將本階段所有新增檔案依相對路徑上傳至 `jpASMR`。
2. 另外只把 `.github/workflows/tinyasr-windows-dll.yml` 這一個工作流程檔複製到 `main` 分支；不需要把 Stage1、Stage2 或應用程式原始碼複製到 `main`。
3. 開啟 GitHub Actions，選擇「TinyASR Windows x64 DLL 建置」，按「Run workflow」，Branch 選 `jpASMR`。
4. 工作流程有分支保護條件；不是在 `jpASMR` 執行時不會進行建置。

GitHub 官方說明：
- https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow
- https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#workflow_dispatch

## 工作流程會執行

1. Windows Server 2022 x64 / MSVC runner。
2. Rust stable + `x86_64-pc-windows-msvc`。
3. `cargo test --features c-api`。
4. `cargo build --release --features c-api --target x86_64-pc-windows-msvc`。
5. Python 3.12 x64、`requirements-dev.txt`、`pytest` 及 `compileall`。
6. 驗證 DLL 是 PE32+ x64、Windows 可載入、`tinyasr_version()` 回傳 10，且存在 Stage2 bridge 需要的 C API 匯出符號。
7. 上傳 `tinyasr.dll`、`SHA256SUMS.txt` 及 `BUILD_INFO.txt`，Artifact 保存 14 天。

## 產物範圍

這個 workflow 只產出並驗證 `tinyasr.dll`，不是完整 portable 程式。Artifact 不含：

- `TinyASR-ASMR.exe` / Tkinter GUI 或 PyInstaller runtime
- Python runtime、NumPy、ONNX Runtime
- FFmpeg
- ASMR VAD `model.onnx`
- TinyASR 日文 `ja.tzf.gz` 與 Silero 相容模型

本階段即使成功，也只代表 Windows x64 DLL 與其匯出 API 通過建置／載入測試；尚未代表 ONNX VAD 或實際音訊端到端辨識已成功。

## 本機驗證 DLL

在 Windows 上可使用 Python 3.11／3.12 執行：

```powershell
python .\scripts\Verify-TinyASRDll.py .\runtime\tinyasr.dll
```

成功時會顯示 x64 架構、API 版本、必要匯出符號數及 SHA-256。若 DLL 缺少相依元件，Windows 載入測試會回報失敗。
