#!/usr/bin/env python3
"""Verify a TinyASR Windows x64 DLL and the jpASMR C ABI exports.

This performs a PE-header check on every platform. On Windows it additionally
loads the DLL, calls tinyasr_version(), and resolves the symbols needed by the
ASMR application. It does not load model files or run ASR inference.
"""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import os
import struct
import sys
from pathlib import Path

EXPECTED_MACHINE = 0x8664  # IMAGE_FILE_MACHINE_AMD64
EXPECTED_OPTIONAL_MAGIC = 0x20B  # PE32+
EXPECTED_API_VERSION = 10
REQUIRED_EXPORTS = (
    "tinyasr_version",
    "tinyasr_load_file",
    "tinyasr_set_threads",
    "tinyasr_free",
    "tinyasr_file_new",
    "tinyasr_file_set_vad_mask",
    "tinyasr_file_push",
    "tinyasr_file_finish_checked",
    "tinyasr_file_next",
    "tinyasr_file_free",
)


class VerificationError(RuntimeError):
    """Raised when a DLL fails a structural or ABI check."""


def configure_console_encoding() -> None:
    """Use UTF-8 for diagnostic output on Windows runners and local consoles.

    GitHub's Windows runner can expose a CP1252 stdout even when Python's
    source is UTF-8. Reconfigure both streams so Traditional Chinese paths and
    diagnostics cannot turn a successful DLL check into a UnicodeEncodeError.
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            reconfigure(encoding="utf-8", errors="backslashreplace")


def inspect_pe(path: Path) -> tuple[int, int]:
    data = path.read_bytes()
    if len(data) < 0x40 or data[:2] != b"MZ":
        raise VerificationError("檔案不是有效的 Windows PE/DOS 映像（缺少 MZ 標頭）。")

    pe_offset = struct.unpack_from("<I", data, 0x3C)[0]
    coff_offset = pe_offset + 4
    optional_offset = coff_offset + 20
    if pe_offset + 4 > len(data) or data[pe_offset : pe_offset + 4] != b"PE\0\0":
        raise VerificationError("找不到有效的 PE\0\0 標記。")
    if optional_offset + 2 > len(data):
        raise VerificationError("PE Optional Header 不完整。")

    machine = struct.unpack_from("<H", data, coff_offset)[0]
    optional_magic = struct.unpack_from("<H", data, optional_offset)[0]
    if machine != EXPECTED_MACHINE:
        raise VerificationError(f"DLL 架構錯誤：Machine=0x{machine:04X}，預期 x64 0x8664。")
    if optional_magic != EXPECTED_OPTIONAL_MAGIC:
        raise VerificationError(
            f"DLL 格式錯誤：OptionalHeader=0x{optional_magic:04X}，預期 PE32+ 0x20B。"
        )
    return machine, optional_magic


def verify_exports(path: Path) -> int:
    if os.name != "nt":
        print("注意：目前不是 Windows，僅完成 PE x64 標頭檢查；未載入 DLL。")
        return -1

    try:
        library = ctypes.WinDLL(str(path.resolve()))
    except OSError as exc:
        raise VerificationError(
            "Windows 無法載入 tinyasr.dll。請檢查 DLL 是否缺少相依元件，或架構是否不符。"
        ) from exc

    missing = [name for name in REQUIRED_EXPORTS if not hasattr(library, name)]
    if missing:
        raise VerificationError("DLL 缺少必要 C API 匯出：" + ", ".join(missing))

    version_fn = library.tinyasr_version
    version_fn.argtypes = []
    version_fn.restype = ctypes.c_uint32
    version = int(version_fn())
    if version != EXPECTED_API_VERSION:
        raise VerificationError(
            f"TinyASR C API 版本不符：DLL 回報 {version}，應用程式要求 {EXPECTED_API_VERSION}。"
        )
    return version


def main() -> int:
    configure_console_encoding()
    parser = argparse.ArgumentParser(description="驗證 TinyASR jpASMR Windows x64 DLL")
    parser.add_argument("dll", type=Path, help="tinyasr.dll 路徑")
    args = parser.parse_args()

    path = args.dll.expanduser().resolve()
    if not path.is_file():
        print(f"錯誤：找不到 DLL：{path}", file=sys.stderr)
        return 2

    try:
        machine, optional_magic = inspect_pe(path)
        version = verify_exports(path)
    except (OSError, VerificationError) as exc:
        print(f"驗證失敗：{exc}", file=sys.stderr)
        return 1

    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    print(f"DLL：{path}")
    print(f"架構：x64 (Machine=0x{machine:04X}, PE32+=0x{optional_magic:04X})")
    print(f"大小：{path.stat().st_size:,} bytes")
    print(f"SHA-256：{digest}")
    if version >= 0:
        print(f"TinyASR C API：{version}")
        print(f"必要匯出符號：{len(REQUIRED_EXPORTS)} 個，全部存在")
        print("Windows DLL 載入：成功")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
