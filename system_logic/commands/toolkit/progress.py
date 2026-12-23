"""Shared Rich progress styling and yt-dlp progress-hook adapter."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from rich.progress import (
    BarColumn,
    DownloadColumn,
    Progress,
    TaskID,
    TaskProgressColumn,
    TextColumn,
    TimeRemainingColumn,
    TransferSpeedColumn,
)


def download_progress() -> Progress:
    """A full-width transfer bar with byte totals, rate, and ETA."""
    return Progress(
        TextColumn("[progress.description]{task.description}"),
        BarColumn(bar_width=None),
        TaskProgressColumn(),
        DownloadColumn(),
        TransferSpeedColumn(),
        TimeRemainingColumn(),
        expand=True,
    )


def ytdlp_progress_hook(progress: Progress, task_id: TaskID, label: str):
    def update(status: dict[str, Any]) -> None:
        state = status.get("status")
        filename = Path(str(status.get("filename") or "")).name
        description = f"{label} · {filename}" if filename else label
        if state == "downloading":
            total = status.get("total_bytes") or status.get("total_bytes_estimate")
            completed = status.get("downloaded_bytes") or 0
            fragment_count = status.get("fragment_count")
            fragment_index = status.get("fragment_index")
            if not total and isinstance(fragment_count, int) and fragment_count > 0:
                total = fragment_count
                completed = fragment_index or 0
            progress.update(
                task_id,
                description=description,
                total=int(total) if total else None,
                completed=int(completed),
            )
        elif state == "finished":
            progress.update(task_id, description=f"{label} · menyiapkan hasil...")

    return update
