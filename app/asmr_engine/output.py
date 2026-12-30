from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Iterable


def _clean_word(text: str) -> str:
    return text.replace("\r", "").replace("\x00", "")


def render_txt(words: Iterable[dict], language: str = "ja") -> str:
    pieces = []
    for word in words:
        text = _clean_word(str(word.get("text", "")))
        if not text:
            continue
        if language == "ja":
            pieces.append(text)
        else:
            if pieces and not bool(word.get("join", False)):
                pieces.append(" ")
            pieces.append(text)
    result = "".join(pieces).strip()
    return result + ("\n" if result else "")


def _timestamp(seconds: float) -> str:
    milliseconds = max(0, int(round(seconds * 1000.0)))
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    secs, millis = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def build_srt_cues(
    words: Iterable[dict],
    language: str = "ja",
    max_chars: int = 30,
    max_duration_seconds: float = 5.5,
    split_gap_seconds: float = 0.8,
) -> list[tuple[float, float, str]]:
    items = []
    for word in words:
        text = _clean_word(str(word.get("text", "")))
        if not text:
            continue
        start = float(word.get("start", 0.0))
        end = float(word.get("end", start))
        if start < 0 or end <= start:
            continue
        items.append((start, end, text, bool(word.get("join", False))))

    cues: list[tuple[float, float, str]] = []
    current: list[str] = []
    cue_start = cue_end = 0.0
    current_chars = 0

    def flush() -> None:
        nonlocal current, current_chars, cue_start, cue_end
        text = "".join(current).strip()
        if text and cue_end > cue_start:
            cues.append((cue_start, cue_end, text))
        current = []
        current_chars = 0

    previous_end = None
    for start, end, text, join in items:
        gap = start - previous_end if previous_end is not None else 0.0
        projected_chars = current_chars + len(text)
        projected_duration = end - cue_start if current else 0.0
        need_split = bool(current) and (
            gap >= split_gap_seconds
            or projected_chars > max_chars
            or projected_duration > max_duration_seconds
            or "\n" in text
        )
        if need_split:
            flush()
        if not current:
            cue_start = start
            cue_end = end
        else:
            cue_end = max(cue_end, end)
        if language != "ja" and current and not join:
            current.append(" ")
        current.append(text.replace("\n", " "))
        current_chars += len(text)
        previous_end = end
    flush()
    return cues


def render_srt(words: Iterable[dict], language: str = "ja") -> str:
    cues = build_srt_cues(words, language=language)
    blocks = []
    for i, (start, end, text) in enumerate(cues, 1):
        # Avoid zero-length captions after millisecond rounding.
        end = max(end, start + 0.04)
        blocks.append(f"{i}\n{_timestamp(start)} --> {_timestamp(end)}\n{text}")
    return "\n\n".join(blocks) + ("\n" if blocks else "")


def write_text_atomic(path: str | Path, content: str) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=target.name + ".", suffix=".tmp", dir=target.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8-sig", newline="\n") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp_name, target)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
    return target
