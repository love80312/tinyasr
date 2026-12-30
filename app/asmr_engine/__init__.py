"""Japanese ASMR transcription engine components.

Runtime requirements are intentionally small: NumPy and ONNX Runtime CPU.
FFmpeg is invoked as a local executable for audio decoding/resampling.
"""

from .config import EngineConfig, VADConfig
from .pipeline import AsmrTranscriptionEngine, TranscriptionResult

__all__ = [
    "EngineConfig",
    "VADConfig",
    "AsmrTranscriptionEngine",
    "TranscriptionResult",
]
