# TinyASR jpASMR 第三階段交付紀錄

## 分支基線

- Repository: `love80312/tinyasr`
- Branch: `jpASMR`
- Checked HEAD: `293243986b044508abbed437f1e7a635ddbba344`
- Commit message: `第二階段已完成：TinyASR 日文 ASMR 離線轉錄工具的應用層原始碼。`
- Stage2 application files are present in this branch. Stage3 adds only the Windows DLL build/verification workflow and its documentation/script.

## 新增檔案

- `.github/workflows/tinyasr-windows-dll.yml`
- `scripts/Verify-TinyASRDll.py`
- `docs/WINDOWS_DLL_STAGE3.md`
- `DELIVERY_NOTES_STAGE3.md`
- `SHA256SUMS_STAGE3.txt`

## 驗證範圍

- Python verification script syntax: checked locally.
- Workflow YAML structure and trigger policy: checked locally.
- Workflow is manual-only (`workflow_dispatch`); it has no push, pull_request, schedule, release, or tag trigger.
- DLL architecture and exported-symbol checks are performed by the Windows workflow; they have not been run in this local container.
- Rust compilation and Rust unit tests are performed by the Windows workflow; they have not been run in this local container because Rust/Cargo are unavailable here.
- Actual ONNX VAD inference, audio transcription and Windows 10 end-to-end GUI tests remain outside this stage.

## GitHub workflow note

The repository default branch is `main`, and neither `main` nor `jpASMR` currently contains a `.github/workflows` directory. GitHub requires a `workflow_dispatch` workflow file to exist on the default branch before the manual Run workflow UI is available. The exact same workflow YAML therefore needs to be added once to `main`, then it can be run with `jpASMR` selected as the source branch.

No remote GitHub branch or file was modified while preparing this delivery.
