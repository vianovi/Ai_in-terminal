"""YouTube-only downloader adapted from the user's via'novi prototype."""
from __future__ import annotations

import ipaddress
import re
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from rich.progress import (
    BarColumn,
    DownloadColumn,
    Progress,
    TaskProgressColumn,
    TextColumn,
    TimeRemainingColumn,
    TransferSpeedColumn,
)

from system_logic.commands.toolkit.progress import download_progress, ytdlp_progress_hook


@dataclass(frozen=True)
class YouTubeVideo:
    url: str
    title: str
    video_id: str
    duration_seconds: int | None
    available_heights: tuple[int, ...]


def inspect_youtube(url: str) -> YouTubeVideo:
    normalized = _validate_youtube_url(url)
    try:
        with _youtube_dl()({
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
            "skip_download": True,
        }) as ydl:
            data = ydl.extract_info(normalized, download=False)
    except Exception as ex:
        raise RuntimeError(_friendly_error(ex)) from None
    if not isinstance(data, dict):
        raise RuntimeError("Informasi video YouTube tidak berhasil dibaca.")
    if data.get("entries"):
        data = next((entry for entry in data["entries"] if isinstance(entry, dict)), data)
    heights = sorted(
        {
            int(item["height"])
            for item in data.get("formats", [])
            if isinstance(item, dict) and str(item.get("height", "")).isdigit()
        }
    )
    duration = data.get("duration")
    return YouTubeVideo(
        url=normalized,
        title=str(data.get("title") or "YouTube video"),
        video_id=str(data.get("id") or ""),
        duration_seconds=int(duration) if isinstance(duration, (int, float)) else None,
        available_heights=tuple(heights),
    )


def download_youtube(
    video: YouTubeVideo,
    *,
    media_type: str,
    output_name: str,
    output_dir: str | Path,
    quality: int | None = None,
    video_mode: str = "quality",
) -> Path:
    """Download video/audio/thumbnail; source title is the default output name."""
    if media_type not in {"video", "audio", "thumbnail"}:
        raise ValueError("Jenis unduhan YouTube harus video, audio, atau thumbnail.")
    destination = Path(output_dir).expanduser()
    destination.mkdir(parents=True, exist_ok=True)
    safe_name = _sanitize_filename(output_name or video.title)

    if media_type == "thumbnail":
        return _download_thumbnail(video, safe_name, destination)
    if media_type == "video":
        if quality is not None and (quality < 144 or quality > 4320):
            raise ValueError("Kualitas video harus berada pada rentang 144–4320p.")
        if video_mode not in {"compat", "quality"}:
            raise ValueError("Pilih mode video kompatibilitas atau kualitas.")
        if video_mode == "compat":
            return _download_compatible_video(video, safe_name, destination, quality)
        options = _base_options(destination, safe_name)
        limit = f"[height<={quality}]" if quality else ""
        options.update(
            format=(
                f"bestvideo[ext=mp4]{limit}+bestaudio[ext=m4a]/"
                f"best[ext=mp4]{limit}/best{limit}/best"
            ),
            merge_output_format="mp4",
        )
        download_name = _unique_stem(destination, safe_name)
        options["outtmpl"] = str(destination / f"{download_name}.%(ext)s")
        result = _download_ytdlp(video, options, destination, download_name, "Video MP4")
        return _ensure_mp4(result, destination, safe_name, video.duration_seconds, quality)

    download_name = _unique_stem(destination, safe_name)
    options = _base_options(destination, download_name)
    options.update(
        format="bestaudio/best",
        postprocessors=[{
            "key": "FFmpegExtractAudio",
            "preferredcodec": "mp3",
            "preferredquality": "0",
        }],
    )
    result = _download_ytdlp(video, options, destination, download_name, "Audio MP3")
    mp3_path = result.with_suffix(".mp3")
    if mp3_path.is_file():
        return mp3_path
    if result.suffix.lower() == ".mp3":
        return result
    raise RuntimeError("yt-dlp selesai, tetapi hasil audio MP3 tidak ditemukan.")


def _download_compatible_video(
    video: YouTubeVideo, name: str, destination: Path, quality: int | None
) -> Path:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("Mode kompatibilitas membutuhkan ffmpeg, tetapi ffmpeg belum tersedia di PATH.")
    limit = f"[height<={quality}]" if quality else ""
    with tempfile.TemporaryDirectory(prefix="ai-term-yt-", dir=destination) as temp_name:
        temporary_dir = Path(temp_name)
        options = {
            **_base_options(temporary_dir, "source"),
            "format": f"bestvideo{limit}+bestaudio/best{limit}/best",
            "merge_output_format": "mkv",
        }
        downloaded = _download_ytdlp(video, options, temporary_dir, "source", "Unduh sumber")
        output_path = _unique_path(destination, name, ".mp4")
        _transcode_compatible(ffmpeg, downloaded, output_path, video.duration_seconds, quality)
        return output_path


def _download_ytdlp(
    video: YouTubeVideo,
    options: dict[str, Any],
    directory: Path,
    name: str,
    label: str,
) -> Path:
    progress = download_progress()
    task_id = progress.add_task(label, total=None)
    options = dict(options)
    options["progress_hooks"] = [ytdlp_progress_hook(progress, task_id, label)]
    try:
        with progress:
            with _youtube_dl()(options) as ydl:
                data = ydl.extract_info(video.url, download=True)
                path = _result_path(data, ydl, directory, name)
    except Exception as ex:
        raise RuntimeError(_friendly_error(ex)) from None
    if not path.is_file():
        raise RuntimeError("Unduhan diproses, tetapi file hasil tidak ditemukan.")
    return path


def _download_thumbnail(video: YouTubeVideo, name: str, destination: Path) -> Path:
    if not video.video_id:
        raise RuntimeError("ID video tidak tersedia untuk mencari thumbnail.")
    candidates = (
        "maxresdefault.jpg",
        "sddefault.jpg",
        "hqdefault.jpg",
        "mqdefault.jpg",
        "default.jpg",
    )
    target = _unique_path(destination, name, ".jpg")
    errors: list[str] = []
    for variant in candidates:
        url = f"https://i.ytimg.com/vi/{urllib.parse.quote(video.video_id)}/{variant}"
        request = urllib.request.Request(
            url,
            headers={"User-Agent": "ai-term-toolkit/1.0", "Accept": "image/jpeg"},
        )
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                content_type = response.headers.get("Content-Type", "").split(";", 1)[0].lower()
                if response.status != 200 or content_type not in {"image/jpeg", "image/jpg"}:
                    continue
                content_length = response.headers.get("Content-Length")
                total = int(content_length) if content_length and content_length.isdigit() else None
                progress = download_progress()
                task_id = progress.add_task(f"Thumbnail · {variant}", total=total)
                written = 0
                with progress, target.open("wb") as output:
                    while chunk := response.read(64 * 1024):
                        output.write(chunk)
                        written += len(chunk)
                        progress.update(task_id, completed=written)
                return target
        except (OSError, urllib.error.URLError, ValueError) as ex:
            errors.append(str(ex))
    target.unlink(missing_ok=True)
    detail = f" ({errors[-1]})" if errors else ""
    raise RuntimeError(f"Thumbnail YouTube tidak berhasil diambil.{detail}")


def _transcode_compatible(
    ffmpeg: str,
    source: Path,
    destination: Path,
    duration: int | None,
    quality: int | None,
) -> None:
    args = ["-y", "-v", "error", "-i", str(source)]
    if quality:
        args.extend(["-vf", f"scale=-2:'if(gt(ih,{quality}),{quality},ih)'"])
    args.extend([
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
        "-progress", "pipe:1", "-nostats", str(destination),
    ])
    error = _run_ffmpeg_progress(ffmpeg, args, destination, duration, "Konversi MP4 · H.264 + AAC")
    if error:
        destination.unlink(missing_ok=True)
        raise RuntimeError(error)


def _ensure_mp4(
    source: Path,
    directory: Path,
    name: str,
    duration: int | None,
    quality: int | None,
) -> Path:
    if source.suffix.lower() == ".mp4":
        return source
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError(
            f"Sumber menghasilkan {source.suffix or 'format non-MP4'}; ffmpeg diperlukan untuk menjadikannya MP4."
        )
    with tempfile.TemporaryDirectory(prefix="ai-term-yt-remux-", dir=directory) as temp_name:
        staged = Path(temp_name) / source.name
        shutil.move(str(source), staged)
        output = _unique_path(directory, name, ".mp4")
        remux_args = [
            "-y", "-v", "error", "-i", str(staged), "-c", "copy",
            "-movflags", "+faststart", "-progress", "pipe:1", "-nostats", str(output),
        ]
        error = _run_ffmpeg_progress(ffmpeg, remux_args, output, duration, "Finalisasi MP4 · remux")
        if not error:
            return output
        output.unlink(missing_ok=True)
        _transcode_compatible(ffmpeg, staged, output, duration, quality)
        return output


def _run_ffmpeg_progress(
    ffmpeg: str,
    args: list[str],
    destination: Path,
    duration: int | None,
    label: str,
) -> str | None:
    command = [ffmpeg, *args]
    columns = (
        TextColumn("[progress.description]{task.description}"),
        BarColumn(bar_width=None),
        TaskProgressColumn(),
        TimeRemainingColumn(),
    )
    with Progress(*columns, expand=True) as progress:
        task_id = progress.add_task(label, total=duration or None)
        try:
            process = subprocess.Popen(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            assert process.stdout is not None
            for line in process.stdout:
                key, _, value = line.strip().partition("=")
                if key == "out_time_ms" and duration:
                    try:
                        seconds = int(value) / 1_000_000
                    except ValueError:
                        continue
                    progress.update(task_id, completed=max(0.0, min(seconds, duration)))
                elif key == "speed" and value:
                    progress.update(task_id, description=f"{label} · {value} real-time")
            stderr = process.stderr.read() if process.stderr else ""
            return_code = process.wait()
        except OSError as ex:
            return f"Gagal menjalankan ffmpeg: {ex}"
    if return_code or not destination.is_file():
        return stderr.strip()[-500:] if stderr.strip() else "FFmpeg gagal memproses video menjadi MP4."
    return None


def _base_options(destination: Path, name: str) -> dict[str, Any]:
    return {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "overwrites": False,
        "retries": 10,
        "fragment_retries": 10,
        "outtmpl": str(destination / f"{name}.%(ext)s"),
    }


def _youtube_dl() -> Any:
    try:
        from yt_dlp import YoutubeDL  # type: ignore[import-untyped]
    except ImportError as ex:
        raise RuntimeError("Downloader YouTube memerlukan yt-dlp.") from ex
    return YoutubeDL


def _validate_youtube_url(url: str) -> str:
    candidate = url.strip()
    parsed = urlparse(candidate)
    host = (parsed.hostname or "").rstrip(".").lower()
    if parsed.scheme not in {"http", "https"} or not host:
        raise ValueError("Tempel URL YouTube yang diawali http:// atau https://.")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        address = None
    if address is not None and not address.is_global:
        raise ValueError("Alamat IP lokal tidak dapat digunakan sebagai sumber YouTube.")
    if parsed.username or parsed.password:
        raise ValueError("URL dengan kredensial tertanam tidak didukung.")
    if not (
        host in {"youtu.be", "youtube.com", "youtube-nocookie.com"}
        or host.endswith((".youtube.com", ".youtube-nocookie.com"))
    ):
        raise ValueError("Mode --yt hanya menerima URL dari YouTube.")
    return candidate


def _sanitize_filename(value: str) -> str:
    clean = re.sub(r"[\x00-\x1f/\\]+", "_", value.strip())
    clean = re.sub(r"\s+", " ", clean).strip(" .")
    if not clean or clean in {".", ".."}:
        raise ValueError("Nama file tidak valid.")
    return clean[:180]


def _result_path(data: Any, ydl: Any, directory: Path, name: str) -> Path:
    if isinstance(data, dict):
        candidates = [data.get("filepath")]
        requested = data.get("requested_downloads")
        if isinstance(requested, list):
            candidates.extend(item.get("filepath") for item in requested if isinstance(item, dict))
        for candidate in candidates:
            if candidate and Path(str(candidate)).is_file():
                return Path(str(candidate))
        try:
            prepared = Path(ydl.prepare_filename(data))
            if prepared.is_file():
                return prepared
            mp3_path = prepared.with_suffix(".mp3")
            if mp3_path.is_file():
                return mp3_path
        except (AttributeError, OSError, TypeError, ValueError):
            pass
    matches = sorted(directory.glob(f"{name}.*"), key=lambda path: path.stat().st_mtime)
    return matches[-1] if matches else directory / name


def _unique_path(directory: Path, stem: str, suffix: str) -> Path:
    candidate = directory / f"{stem}{suffix}"
    index = 1
    while candidate.exists():
        candidate = directory / f"{stem} ({index}){suffix}"
        index += 1
    return candidate


def _unique_stem(directory: Path, stem: str) -> str:
    candidate = stem
    index = 1
    while any(directory.glob(f"{candidate}.*")):
        candidate = f"{stem} ({index})"
        index += 1
    return candidate


def _friendly_error(error: Exception) -> str:
    message = str(error).strip()
    if message.startswith("ERROR: "):
        message = message[7:]
    if "Unsupported URL" in message:
        return "YouTube tidak dapat mengenali URL ini. Pastikan tautan video valid dan dapat diakses."
    return message or "Engine YouTube gagal memproses video."
