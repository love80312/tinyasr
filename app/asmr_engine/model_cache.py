from __future__ import annotations

import gzip
import hashlib
import os
import tempfile
from pathlib import Path


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def ensure_uncompressed_gzip(source_gz: str | Path, cache_dir: str | Path) -> Path:
    """Expand a gzipped model into an application-local cache atomically.

    The cache is outside the Windows user profile when the application is
    deployed portably beside its executable. A source hash prevents stale
    model files from being reused after the bundled model changes.
    """
    source = Path(source_gz)
    target_dir = Path(cache_dir)
    if not source.is_file():
        raise FileNotFoundError(f"找不到壓縮模型：{source}")
    target_dir.mkdir(parents=True, exist_ok=True)

    target = target_dir / source.name[:-3]
    stamp = target.with_suffix(target.suffix + ".source-sha256")
    source_hash = _sha256_file(source)
    if target.is_file() and stamp.is_file():
        try:
            if stamp.read_text(encoding="ascii").strip() == source_hash:
                return target
        except OSError:
            pass

    fd, temporary_name = tempfile.mkstemp(prefix=target.name + ".", suffix=".tmp", dir=target_dir)
    os.close(fd)
    temporary = Path(temporary_name)
    try:
        with gzip.open(source, "rb") as compressed, temporary.open("wb") as raw:
            while True:
                block = compressed.read(1024 * 1024)
                if not block:
                    break
                raw.write(block)
            raw.flush()
            os.fsync(raw.fileno())
        os.replace(temporary, target)
        stamp_tmp = stamp.with_suffix(stamp.suffix + ".tmp")
        stamp_tmp.write_text(source_hash + "\n", encoding="ascii")
        os.replace(stamp_tmp, stamp)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise
    return target
