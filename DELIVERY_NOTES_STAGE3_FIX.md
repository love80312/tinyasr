# TinyASR jpASMR Stage 3 驗證腳本修正

## 基線

- Repository: `love80312/tinyasr`
- Branch: `jpASMR`
- Workflow run: `52768680858`
- Failed run commit: `892469ff84fa4779722865f7bf94dcb111336b87`

## 問題與修正

Windows x64 runner 的 Python `stdout` 使用 CP1252。DLL 架構、載入、API 匯出與版本檢查已經執行到結果輸出階段，但驗證腳本列印繁體中文冒號時觸發 `UnicodeEncodeError`。

本修正版在 `main()` 開始時，將 `stdout` 與 `stderr` 設定為 UTF-8，並使用 `backslashreplace` 作為不可編碼字元的保護策略。沒有改動 DLL 檢查邏輯、必要匯出清單或 API 版本要求。

## 已確認的 Workflow 結果

- Rust 單元測試（含 C API）：成功。
- Windows x64 DLL 編譯：成功。
- Python 測試與語法檢查：成功。
- DLL 架構、載入、必要 C API 匯出及 API 版本檢查：已執行至成功檢查後的摘要列印階段；原 run 僅因輸出編碼而在摘要列印時失敗。
- 因驗證步驟失敗，產物整理及 Artifact 上傳被略過。
- 修正後已在本機以 `PYTHONIOENCODING=cp1252` 模擬原 Windows 主控台編碼，使用合成 PE32+ x64 標頭執行腳本；確認繁體中文摘要可正常輸出，PE 標頭檢查通過。這不是實際 Windows DLL 載入測試，仍須由下一次 Actions run 驗證。

## 本次交付

只修改 `scripts/Verify-TinyASRDll.py`。Workflow、Rust 核心、C API 及應用層程式碼均不需重複上傳。
