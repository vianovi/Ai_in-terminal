"""Jaga lokasi skrip arsip dan dokumen yang memiliki referensi relatif."""
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]


def test_historical_files_stay_in_their_documented_locations():
    for name in ("fix_streaming.py", "scratch_test_api.py"):
        assert (ROOT / "dev_tools" / "archive" / name).is_file()
        assert not (ROOT / name).exists()
    assert (ROOT / "docs" / "reports" / "legacy" / "phase1_audit.md").is_file()
    assert (ROOT / "tests" / "test_less_stream.py").is_file()
    assert not (ROOT / "test_less_stream.py").exists()
    guide = ROOT / "docs" / "guide" / "index.html"
    assert guide.is_file()
    assert not (ROOT / "project_guide" / "index.html").exists()
    scripts = re.findall(r'<script src="([^"]+\.js)"', guide.read_text())
    assert len(scripts) == 3
    assert all((guide.parent / path).is_file() for path in scripts)