"""Select a downloader based on the source URL, without probing unknown sites."""
from __future__ import annotations

import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from system_logic.commands.toolkit.progress import download_progress


_GALLERY_DL_HOSTS = {
    "gofile.io",
    "mixdrop.com",
    "mixdrop.net",
    "mixdrop.top",
    "mixdrop.ag",
    "mixdrop.bz",
}


def select_engine(url: str) -> str:
    """Pick an engine for known hosts; unknown URLs keep existing detection flow."""
    host = (urlparse(url.strip()).hostname or "").lower().rstrip(".")
    if any(host == domain or host.endswith("." + domain) for domain in _GALLERY_DL_HOSTS):
        return "gallery-dl"
    return "auto"


def download_with_gallery_dl(url: str, output_dir: str | Path) -> dict[str, Any]:
    """Download a known gallery/file-host URL using gallery-dl's own extractor."""
    destination = Path(output_dir).expanduser()
    executable = shutil.which("gallery-dl")
    command = ([executable] if executable else [sys.executable, "-m", "gallery_dl"])
    command.extend(["--directory", str(destination), _gallery_dl_url(url)])
    try:
        result = _run_gallery_dl(command, destination)
    except OSError as ex:
        return {"status": "error", "message": f"Tidak dapat menjalankan gallery-dl: {ex}"}

    if result.returncode == 0:
        return {"status": "ok", "output_dir": str(destination)}

    detail = _concise_error(result.stderr or result.stdout)
    if result.returncode == 1 and "No module named" in detail:
        detail = "Engine gallery-dl belum terpasang. Pasang dependensi toolkit lalu coba lagi."
    elif not detail:
        detail = f"gallery-dl berhenti dengan kode {result.returncode}."
    return {"status": "error", "message": detail}


def _run_gallery_dl(command: list[str], destination: Path) -> subprocess.CompletedProcess[str]:
    destination.mkdir(parents=True, exist_ok=True)
    before = {
        path.resolve(): path.stat().st_size
        for path in destination.rglob("*")
        if path.is_file()
    }
    process = subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    result_box: list[tuple[str, str]] = []

    def collect_output() -> None:
        stdout, stderr = process.communicate()
        result_box.append((stdout or "", stderr or ""))

    reader = threading.Thread(target=collect_output, daemon=True)
    reader.start()
    progress = download_progress()
    task_id = progress.add_task("gallery-dl · menyiapkan unduhan", total=None)
    try:
        with progress:
            while reader.is_alive():
                completed = _new_file_bytes(destination, before)
                progress.update(
                    task_id,
                    completed=completed,
                    description="gallery-dl · mengunduh (total tidak diinformasikan server)",
                )
                reader.join(timeout=0.15)
            reader.join()
            if result_box:
                stdout, stderr = result_box[0]
            else:
                stdout, stderr = "", "gallery-dl tidak mengembalikan hasil proses."
            return_code = process.returncode or 0
    except KeyboardInterrupt:
        process.terminate()
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()
        raise
    return subprocess.CompletedProcess(command, return_code, stdout, stderr)


def _new_file_bytes(destination: Path, before: dict[Path, int]) -> int:
    downloaded = 0
    for path in destination.rglob("*"):
        try:
            if not path.is_file():
                continue
            resolved = path.resolve()
            current_size = path.stat().st_size
            downloaded += max(0, current_size - before.get(resolved, 0))
        except OSError:
            continue
    return downloaded


def _gallery_dl_url(url: str) -> str:
    """Convert GoFile's shard download endpoint to gallery-dl's folder URL."""
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    parts = [part for part in parsed.path.split("/") if part]
    if host.endswith(".gofile.io") and len(parts) >= 3 and parts[:2] == ["download", "web"]:
        return f"https://gofile.io/d/{parts[2]}"
    return url


def _concise_error(output: str) -> str:
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    if not lines:
        return ""
    # Keep the useful final diagnostic, not progress output or a Python traceback.
    for line in reversed(lines):
        if "traceback" not in line.lower() and not line.startswith("File \""):
            return line.removeprefix("[error] ").removeprefix("ERROR: ")
    return lines[-1]
