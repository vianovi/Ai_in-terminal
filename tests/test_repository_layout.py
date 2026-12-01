"""Jaga lokasi skrip arsip dan dokumen yang memiliki referensi relatif."""
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_historical_files_stay_in_their_documented_locations():
    for name in ("fix_streaming.py", "scratch_test_api.py"):
        assert (ROOT / "dev_tools" / "archive" / name).is_file()
        assert not (ROOT / name).exists()
    assert (ROOT / "docs" / "reports" / "legacy" / "phase1_audit.md").is_file()
    assert (ROOT / "tests" / "test_less_stream.py").is_file()
    assert not (ROOT / "test_less_stream.py").exists()
    for name in ("cp_001_fase1_5.js", "cp_002_cleanup.js", "cp_003_root_commands_audit.js"):
        assert (ROOT / "project_guide" / "update_checkpoints" / name).is_file()