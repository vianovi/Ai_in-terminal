#!/usr/bin/env python3
"""Backup non-secret configuration and history files from ~/.config/ai-term into backup_config/."""
from __future__ import annotations

import hashlib
import shutil
import sys
from pathlib import Path

SOURCE_DIR = Path.home() / ".config" / "ai-term"
REPO_ROOT = Path(__file__).resolve().parents[1]
BACKUP_DIR = REPO_ROOT / "backup_config"

# Explicit allowlist: NEVER include secrets.fish, memory.json, last_error.json, or logs.
FILES_TO_BACKUP = [
    ("config.json", "config.json"),
    ("mon_config.json", "mon_config.json"),
    ("run_profile.json", "run_profile.json"),
    ("mon_data/history.db", "mon_data/history.db"),
]


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def main(argv: list[str]) -> int:
    check_only = "--check" in argv
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    outdated: list[str] = []
    copied: list[str] = []

    for src_rel, dst_rel in FILES_TO_BACKUP:
        src = SOURCE_DIR / src_rel
        dst = BACKUP_DIR / dst_rel
        if not src.is_file():
            print(f"[SKIP] Sumber tidak ditemukan: {src}")
            continue
        if dst.is_file() and _sha256(src) == _sha256(dst):
            continue
        outdated.append(dst_rel)
        if not check_only:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            copied.append(dst_rel)

    if check_only:
        if outdated:
            print(f"[OUTDATED] Backup belum sinkron: {', '.join(outdated)}")
            return 1
        print("[OK] backup_config/ sudah sinkron dengan ~/.config/ai-term/.")
        return 0

    if copied:
        print(f"[OK] Berhasil backup {len(copied)} file ke {BACKUP_DIR}: {', '.join(copied)}")
    else:
        print(f"[OK] Semua file di {BACKUP_DIR} sudah up to date.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
