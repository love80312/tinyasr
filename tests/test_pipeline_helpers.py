from pathlib import Path

from asmr_engine.pipeline import AsmrTranscriptionEngine


def test_output_stem_avoids_existing_txt_or_srt(tmp_path: Path):
    (tmp_path / "sample.txt").write_text("existing", encoding="utf-8")
    assert AsmrTranscriptionEngine._available_output_stem("sample", tmp_path) == "sample (2)"

    (tmp_path / "sample (2).srt").write_text("existing", encoding="utf-8")
    assert AsmrTranscriptionEngine._available_output_stem("sample", tmp_path) == "sample (3)"
