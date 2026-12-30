from __future__ import annotations

import ctypes
import os
import sys
import threading
import traceback
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from asmr_engine.config import EngineConfig, VADConfig
from asmr_engine.pipeline import AsmrTranscriptionEngine

SUPPORTED_EXTENSIONS = {
    ".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg", ".opus", ".wma",
    ".mp4", ".mkv", ".mov", ".webm",
}


def application_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[1]


def lower_process_priority() -> None:
    """Make the GUI less disruptive while the single-thread CPU models run."""
    if os.name != "nt":
        return
    try:
        kernel32 = ctypes.windll.kernel32
        current_process = kernel32.GetCurrentProcess()
        # BELOW_NORMAL_PRIORITY_CLASS; this does not change CPU affinity or
        # reduce model accuracy. It only yields more readily to other apps.
        kernel32.SetPriorityClass(current_process, 0x00004000)
    except Exception:
        pass


class AsmrApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("TinyASR 日文 ASMR 離線轉錄")
        self.root.geometry("820x620")
        self.root.minsize(680, 500)

        self.root_dir = application_root()
        self.files: list[Path] = []
        self.cancel_event: threading.Event | None = None
        self.worker: threading.Thread | None = None
        self.closing = False

        self.output_var = tk.StringVar(value="")
        self.threshold_var = tk.StringVar(value="0.50")
        self.negative_var = tk.StringVar(value="0.35")
        self.status_var = tk.StringVar(value="請加入音訊或影片檔。")
        self.progress_var = tk.DoubleVar(value=0.0)

        self._build_ui()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self) -> None:
        outer = ttk.Frame(self.root, padding=12)
        outer.pack(fill="both", expand=True)

        title = ttk.Label(outer, text="日文 ASMR 語音轉文字", font=("Microsoft JhengHei UI", 15, "bold"))
        title.pack(anchor="w")
        subtitle = ttk.Label(
            outer,
            text="離線辨識｜耳語與氣音優先保留｜輸出 TXT / SRT｜支援單檔與資料夾批次",
        )
        subtitle.pack(anchor="w", pady=(2, 10))

        file_frame = ttk.LabelFrame(outer, text="輸入檔案", padding=8)
        file_frame.pack(fill="both", expand=True)

        toolbar = ttk.Frame(file_frame)
        toolbar.pack(fill="x", pady=(0, 6))
        ttk.Button(toolbar, text="加入檔案…", command=self._add_files).pack(side="left")
        ttk.Button(toolbar, text="加入資料夾…", command=self._add_folder).pack(side="left", padx=(6, 0))
        ttk.Button(toolbar, text="移除選取", command=self._remove_selected).pack(side="left", padx=(6, 0))
        ttk.Button(toolbar, text="清空清單", command=self._clear).pack(side="left", padx=(6, 0))

        columns = ("name", "folder")
        self.tree = ttk.Treeview(file_frame, columns=columns, show="headings", selectmode="extended", height=10)
        self.tree.heading("name", text="檔案名稱")
        self.tree.heading("folder", text="所在資料夾")
        self.tree.column("name", width=240, minwidth=140, stretch=False)
        self.tree.column("folder", width=460, minwidth=220, stretch=True)
        self.tree.pack(side="left", fill="both", expand=True)
        scrollbar = ttk.Scrollbar(file_frame, orient="vertical", command=self.tree.yview)
        scrollbar.pack(side="right", fill="y")
        self.tree.configure(yscrollcommand=scrollbar.set)

        output_frame = ttk.LabelFrame(outer, text="輸出位置", padding=8)
        output_frame.pack(fill="x", pady=(10, 0))
        output_row = ttk.Frame(output_frame)
        output_row.pack(fill="x")
        ttk.Entry(output_row, textvariable=self.output_var).pack(side="left", fill="x", expand=True)
        ttk.Button(output_row, text="選擇資料夾…", command=self._choose_output).pack(side="left", padx=(6, 0))
        ttk.Label(output_frame, text="留空：各結果儲存於原始檔案所在資料夾。", foreground="#666666").pack(anchor="w", pady=(4, 0))

        advanced = ttk.LabelFrame(outer, text="ASMR VAD 門檻（初始參考值）", padding=8)
        advanced.pack(fill="x", pady=(10, 0))
        row = ttk.Frame(advanced)
        row.pack(fill="x")
        ttk.Label(row, text="開始門檻").pack(side="left")
        ttk.Entry(row, textvariable=self.threshold_var, width=8).pack(side="left", padx=(6, 16))
        ttk.Label(row, text="結束門檻").pack(side="left")
        ttk.Entry(row, textvariable=self.negative_var, width=8).pack(side="left", padx=(6, 0))
        ttk.Label(
            advanced,
            text="預設 0.50 / 0.35；這是模型參考起點，仍需用實際 ASMR 音檔校準，不會自動降低門檻。",
            foreground="#666666",
        ).pack(anchor="w", pady=(4, 0))

        action = ttk.Frame(outer)
        action.pack(fill="x", pady=(12, 4))
        self.start_button = ttk.Button(action, text="開始辨識", command=self._start)
        self.start_button.pack(side="left")
        self.cancel_button = ttk.Button(action, text="取消", command=self._cancel, state="disabled")
        self.cancel_button.pack(side="left", padx=(8, 0))
        ttk.Label(action, textvariable=self.status_var).pack(side="left", padx=(12, 0), fill="x", expand=True)

        self.progress = ttk.Progressbar(outer, variable=self.progress_var, maximum=100, mode="determinate")
        self.progress.pack(fill="x", pady=(4, 8))

        log_frame = ttk.LabelFrame(outer, text="執行紀錄", padding=6)
        log_frame.pack(fill="both", expand=False)
        self.log = tk.Text(log_frame, height=7, wrap="word", state="disabled", font=("Consolas", 9))
        self.log.pack(side="left", fill="both", expand=True)
        log_scroll = ttk.Scrollbar(log_frame, orient="vertical", command=self.log.yview)
        log_scroll.pack(side="right", fill="y")
        self.log.configure(yscrollcommand=log_scroll.set)

    def _append_log(self, text: str) -> None:
        self.log.configure(state="normal")
        self.log.insert("end", text.rstrip() + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _add_path(self, path: Path) -> None:
        try:
            resolved = path.resolve()
        except OSError:
            resolved = path.absolute()
        key = str(resolved).casefold()
        if any(str(existing).casefold() == key for existing in self.files):
            return
        self.files.append(resolved)
        iid = str(len(self.files) - 1)
        self.tree.insert("", "end", iid=iid, values=(resolved.name, str(resolved.parent)))

    def _rebuild_tree(self) -> None:
        for item in self.tree.get_children():
            self.tree.delete(item)
        for index, path in enumerate(self.files):
            self.tree.insert("", "end", iid=str(index), values=(path.name, str(path.parent)))

    def _add_files(self) -> None:
        selected = filedialog.askopenfilenames(
            parent=self.root,
            title="選擇 ASMR 音訊或影片",
            filetypes=[
                ("支援的音訊／影片", "*.mp3 *.wav *.flac *.m4a *.aac *.ogg *.opus *.wma *.mp4 *.mkv *.mov *.webm"),
                ("所有檔案", "*.*"),
            ],
        )
        for name in selected:
            path = Path(name)
            if path.suffix.lower() in SUPPORTED_EXTENSIONS:
                self._add_path(path)
        self.status_var.set(f"已加入 {len(self.files)} 個檔案。")

    def _add_folder(self) -> None:
        selected = filedialog.askdirectory(parent=self.root, title="選擇要批次處理的資料夾")
        if not selected:
            return
        folder = Path(selected)
        found = sorted(
            (path for path in folder.rglob("*") if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS),
            key=lambda path: str(path).casefold(),
        )
        for path in found:
            self._add_path(path)
        self.status_var.set(f"資料夾掃描完成，目前共 {len(self.files)} 個檔案。")

    def _remove_selected(self) -> None:
        selected = {int(iid) for iid in self.tree.selection()}
        self.files = [path for index, path in enumerate(self.files) if index not in selected]
        self._rebuild_tree()
        self.status_var.set(f"目前共 {len(self.files)} 個檔案。")

    def _clear(self) -> None:
        if self.worker and self.worker.is_alive():
            return
        self.files.clear()
        self._rebuild_tree()
        self.status_var.set("已清空清單。")

    def _choose_output(self) -> None:
        selected = filedialog.askdirectory(parent=self.root, title="選擇 TXT / SRT 輸出資料夾")
        if selected:
            self.output_var.set(selected)

    def _make_config(self) -> EngineConfig:
        try:
            positive = float(self.threshold_var.get().strip())
            negative = float(self.negative_var.get().strip())
        except ValueError as exc:
            raise ValueError("VAD 門檻必須是 0 到 1 之間的數字") from exc
        return EngineConfig(
            ffmpeg_path=self.root_dir / "runtime" / "ffmpeg.exe",
            tinyasr_dll_path=self.root_dir / "runtime" / "tinyasr.dll",
            asr_model_gz_path=self.root_dir / "models" / "ja.tzf.gz",
            silero_vad_gz_path=self.root_dir / "models" / "silero_vad.onnx.gz",
            asmr_vad_onnx_path=self.root_dir / "models" / "whisper_asmr_vad" / "model.onnx",
            work_dir=self.root_dir / "cache",
            language="ja",
            beam=4,
            threads=1,
            decode_chunk_seconds=4,
            vad=VADConfig(positive_threshold=positive, negative_threshold=negative),
        )

    def _start(self) -> None:
        if self.worker and self.worker.is_alive():
            return
        if not self.files:
            messagebox.showinfo("尚未加入檔案", "請先加入音訊／影片檔，或選擇資料夾批次處理。", parent=self.root)
            return
        try:
            config = self._make_config()
            config.vad.validate()
        except ValueError as exc:
            messagebox.showerror("設定錯誤", str(exc), parent=self.root)
            return

        queue = list(self.files)
        output_dir = self.output_var.get().strip()
        self.cancel_event = threading.Event()
        self.start_button.configure(state="disabled")
        self.cancel_button.configure(state="normal")
        self.progress.configure(mode="indeterminate")
        self.progress.start(12)
        self.status_var.set("載入離線模型…")
        self._append_log(f"開始處理：{len(queue)} 個檔案；VAD／ASR 均為單執行緒。")

        self.worker = threading.Thread(
            target=self._worker_run,
            args=(config, queue, Path(output_dir) if output_dir else None, self.cancel_event),
            daemon=True,
        )
        self.worker.start()

    def _worker_run(self, config: EngineConfig, queue: list[Path], output_dir: Path | None, cancel_event: threading.Event) -> None:
        successes = 0
        failures = 0
        engine = None
        try:
            engine = AsmrTranscriptionEngine(config, progress=self._post_progress)
            for index, path in enumerate(queue, 1):
                if cancel_event.is_set():
                    break
                self._post_log(f"[{index}/{len(queue)}] 開始：{path}")
                try:
                    result = engine.transcribe_file(path, output_dir=output_dir, cancel_event=cancel_event)
                    successes += 1
                    self._post_log(
                        f"完成：{result.text_path.name} / {result.srt_path.name}；"
                        f"偵測語音 {result.detected_speech_seconds:.1f} 秒；"
                        f"辨識詞項 {result.recognized_word_count}；"
                        f"耗時 {result.elapsed_seconds:.1f} 秒。"
                    )
                except InterruptedError:
                    self._post_log(f"已取消：{path.name}")
                    break
                except Exception as exc:
                    failures += 1
                    self._post_log(f"失敗：{path.name}\n{exc}")
        except Exception as exc:
            failures += 1
            self._post_log(f"初始化失敗：{exc}\n{traceback.format_exc()}")
        finally:
            if engine is not None:
                engine.close()
            self._post_finished(successes, failures, cancel_event.is_set())

    def _post_progress(self, phase: str, current: int, total: int) -> None:
        if self.closing:
            return
        def update() -> None:
            if self.closing:
                return
            self.status_var.set(phase)
            if total > 0:
                self.progress.stop()
                self.progress.configure(mode="determinate", maximum=total)
                self.progress_var.set(min(current, total))
            else:
                self.progress.stop()
                self.progress.configure(mode="indeterminate")
                self.progress.start(12)
        try:
            self.root.after(0, update)
        except tk.TclError:
            pass

    def _post_log(self, text: str) -> None:
        if self.closing:
            return
        try:
            self.root.after(0, lambda: self._append_log(text) if not self.closing else None)
        except tk.TclError:
            pass

    def _post_finished(self, successes: int, failures: int, cancelled: bool) -> None:
        if self.closing:
            return
        def update() -> None:
            if self.closing:
                return
            self.progress.stop()
            self.progress.configure(mode="determinate", maximum=100)
            self.progress_var.set(100 if successes or failures else 0)
            self.start_button.configure(state="normal")
            self.cancel_button.configure(state="disabled")
            status = "已取消" if cancelled else "全部完成"
            self.status_var.set(f"{status}：成功 {successes}、失敗 {failures}。")
            self._append_log(self.status_var.get())
        try:
            self.root.after(0, update)
        except tk.TclError:
            pass

    def _cancel(self) -> None:
        if self.cancel_event is not None:
            self.cancel_event.set()
            self.status_var.set("正在停止目前工作…")
            self.cancel_button.configure(state="disabled")

    def _on_close(self) -> None:
        if self.worker and self.worker.is_alive():
            if not messagebox.askyesno("確認關閉", "辨識仍在執行。要取消工作並在停止後關閉嗎？", parent=self.root):
                return
            self.closing = True
            if self.cancel_event is not None:
                self.cancel_event.set()
            self.root.after(150, self._wait_for_worker_before_close)
            return
        self.root.destroy()

    def _wait_for_worker_before_close(self) -> None:
        if self.worker and self.worker.is_alive():
            self.root.after(150, self._wait_for_worker_before_close)
        else:
            self.root.destroy()


def main() -> int:
    lower_process_priority()
    root = tk.Tk()
    AsmrApp(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
