from __future__ import annotations

import ctypes
import json
import os
from pathlib import Path
from typing import Any

import numpy as np


class TinyASRError(RuntimeError):
    pass


class TinyASRFile:
    def __init__(self, library, models, handle):
        self._lib = library
        self._models = models
        self._handle = handle
        self._closed = False

    def set_vad_mask(self, mask_40ms: bytes) -> None:
        if self._closed:
            raise TinyASRError("TinyASR file handle 已關閉")
        if not mask_40ms:
            raise TinyASRError("外部 VAD mask 是空的")
        flags = (ctypes.c_uint8 * len(mask_40ms)).from_buffer_copy(mask_40ms)
        error = ctypes.create_string_buffer(512)
        ok = self._lib.tinyasr_file_set_vad_mask(
            self._handle, flags, len(mask_40ms), error, len(error)
        )
        if ok != 1:
            raise TinyASRError(error.value.decode("utf-8", errors="replace") or "TinyASR 設定 VAD mask 失敗")

    def push(self, samples: np.ndarray) -> None:
        if self._closed:
            raise TinyASRError("TinyASR file handle 已關閉")
        pcm = np.ascontiguousarray(samples, dtype=np.float32).reshape(-1)
        if not pcm.size:
            return
        if not np.isfinite(pcm).all():
            raise ValueError("送入 TinyASR 的音訊含有 NaN 或 infinity")
        pointer = pcm.ctypes.data_as(ctypes.POINTER(ctypes.c_float))
        self._lib.tinyasr_file_push(self._handle, pointer, int(pcm.size))

    def finish_checked(self) -> None:
        if self._closed:
            raise TinyASRError("TinyASR file handle 已關閉")
        error = ctypes.create_string_buffer(512)
        ok = self._lib.tinyasr_file_finish_checked(self._handle, error, len(error))
        if ok != 1:
            raise TinyASRError(error.value.decode("utf-8", errors="replace") or "TinyASR 音訊結束驗證失敗")

    def drain(self) -> list[dict[str, Any]]:
        if self._closed:
            raise TinyASRError("TinyASR file handle 已關閉")
        result: list[dict[str, Any]] = []
        while True:
            raw = self._lib.tinyasr_file_next(self._handle)
            if raw is None:
                break
            try:
                payload = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise TinyASRError(f"TinyASR 回傳無效 JSON：{exc}") from exc
            if not isinstance(payload, list):
                raise TinyASRError("TinyASR 回傳格式不是 JSON array")
            for word in payload:
                if not isinstance(word, dict) or "text" not in word:
                    continue
                start = float(word.get("start", 0.0))
                end = float(word.get("end", start))
                if start < 0 or end < start:
                    raise TinyASRError("TinyASR 回傳無效時間戳")
                result.append({
                    "text": str(word["text"]),
                    "start": start,
                    "end": end,
                    "join": bool(word.get("join", False)),
                })
        return result

    def close(self) -> None:
        if not self._closed:
            self._lib.tinyasr_file_free(self._handle)
            self._handle = None
            self._closed = True

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()


class TinyASRBridge:
    """Small ctypes wrapper around TinyASR's versioned C API."""

    def __init__(
        self,
        dll_path: str | Path,
        asr_model_path: str | Path,
        silero_compat_path: str | Path,
        language: str = "ja",
        beam: int = 1,
    ):
        dll = Path(dll_path)
        asr = Path(asr_model_path)
        vad = Path(silero_compat_path)
        for label, path in (("TinyASR DLL", dll), ("ASR model", asr), ("Silero compatibility model", vad)):
            if not path.is_file():
                raise FileNotFoundError(f"找不到 {label}：{path}")
        if beam < 1:
            raise ValueError("beam must be >= 1")

        # Keep Windows DLL dependency lookup local to the app folder.
        self._dll_directory = None
        self._lib = None
        self._models = None
        self._language = language.encode("ascii")
        self._beam = int(beam)
        try:
            if hasattr(os, "add_dll_directory"):
                self._dll_directory = os.add_dll_directory(str(dll.parent))
            self._lib = ctypes.CDLL(str(dll))
            self._declare_signatures()
            api_version = int(self._lib.tinyasr_version())
            if api_version != 10:
                raise TinyASRError(
                    f"TinyASR API 版本不符：目前程式要求 10，DLL 回報 {api_version}"
                )

            error = ctypes.create_string_buffer(512)
            self._models = self._lib.tinyasr_load_file(
                str(asr).encode("utf-8"), str(vad).encode("utf-8"), error, len(error)
            )
            if not self._models:
                raise TinyASRError(error.value.decode("utf-8", errors="replace") or "TinyASR 載入模型失敗")
            # Explicit one-thread setting. No worker pool is created for the model.
            self._lib.tinyasr_set_threads(self._models, 1)
        except BaseException:
            if self._models and self._lib is not None:
                try:
                    self._lib.tinyasr_free(self._models)
                finally:
                    self._models = None
            if self._dll_directory is not None:
                self._dll_directory.close()
                self._dll_directory = None
            raise

    def _declare_signatures(self) -> None:
        lib = self._lib
        required = (
            "tinyasr_file_set_vad_mask",
            "tinyasr_file_finish_checked",
        )
        missing = [name for name in required if not hasattr(lib, name)]
        if missing:
            raise TinyASRError(
                "目前載入的 tinyasr.dll 不含 jpASMR 外部 VAD API（"
                + ", ".join(missing)
                + "）。請使用本分支修改後的原始碼重新建置 DLL。"
            )
        lib.tinyasr_version.argtypes = []
        lib.tinyasr_version.restype = ctypes.c_uint32
        lib.tinyasr_load_file.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_size_t]
        lib.tinyasr_load_file.restype = ctypes.c_void_p
        lib.tinyasr_set_threads.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        lib.tinyasr_set_threads.restype = None
        lib.tinyasr_file_new.argtypes = [
            ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32, ctypes.c_char_p, ctypes.c_size_t
        ]
        lib.tinyasr_file_new.restype = ctypes.c_void_p
        lib.tinyasr_file_set_vad_mask.argtypes = [
            ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint8), ctypes.c_size_t, ctypes.c_char_p, ctypes.c_size_t
        ]
        lib.tinyasr_file_set_vad_mask.restype = ctypes.c_int
        lib.tinyasr_file_push.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_float), ctypes.c_size_t]
        lib.tinyasr_file_push.restype = None
        lib.tinyasr_file_finish_checked.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_size_t]
        lib.tinyasr_file_finish_checked.restype = ctypes.c_int
        lib.tinyasr_file_next.argtypes = [ctypes.c_void_p]
        lib.tinyasr_file_next.restype = ctypes.c_char_p
        lib.tinyasr_file_free.argtypes = [ctypes.c_void_p]
        lib.tinyasr_file_free.restype = None
        lib.tinyasr_free.argtypes = [ctypes.c_void_p]
        lib.tinyasr_free.restype = None

    def new_file(self) -> TinyASRFile:
        error = ctypes.create_string_buffer(512)
        handle = self._lib.tinyasr_file_new(
            self._models, self._language, self._beam, error, len(error)
        )
        if not handle:
            raise TinyASRError(error.value.decode("utf-8", errors="replace") or "TinyASR 建立檔案工作失敗")
        return TinyASRFile(self._lib, self._models, handle)

    def close(self) -> None:
        models = getattr(self, "_models", None)
        if models:
            self._lib.tinyasr_free(models)
            self._models = None
        directory = getattr(self, "_dll_directory", None)
        if directory is not None:
            directory.close()
            self._dll_directory = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()
