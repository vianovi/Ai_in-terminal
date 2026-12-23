"""Interactive YouTube-only video and music download flow."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from system_logic.commands.toolkit.documents import default_output_dir
from system_logic.commands.toolkit.presentation import field, section
from system_logic.commands.toolkit.youtube_downloader import (
    YouTubeVideo,
    download_youtube,
    inspect_youtube,
)
from system_logic.terminal.ansi import (
    print_brief_error,
    print_info,
    print_success,
    prompt_text,
)


def handle(argv: list[str], _cfg: dict[str, Any]) -> int:
    args = [arg for arg in argv if arg != "--yt"]
    if args and args[0] in {"-h", "--help", "help"}:
        print_help()
        return 0
    if len(args) > 1 or any(arg.startswith("-") for arg in args):
        print_brief_error("Gunakan: toolkit download --yt [URL YouTube].")
        return 2

    try:
        url = args[0] if args else prompt_text("Tempel URL video YouTube › ").strip()
        if not url:
            print_info("Dibatalkan; URL belum diisi.")
            return 0
        print_info("Membaca informasi video YouTube...")
        video = inspect_youtube(url)
        _show_video(video)
        action = _choose_media()
        if action is None:
            print_info("Unduhan dibatalkan.")
            return 0

        quality = _choose_quality(video) if action == "video" else None
        video_mode = _choose_video_mode() if action == "video" else "quality"
        name = _choose_name(video.title)
        category = {"video": "media", "audio": "audio", "thumbnail": "thumbnails"}[action]
        default_dir = default_output_dir(category)
        location = prompt_text(f"Folder tujuan (Enter = {default_dir}) › ").strip()
        output_dir = Path(location).expanduser() if location else default_dir

        section("RINGKASAN UNDUHAN YOUTUBE")
        field("Jenis", {"video": "Video MP4", "audio": "Musik MP3", "thumbnail": "Thumbnail JPG"}[action])
        if action == "video":
            field("Kualitas", _quality_label(quality))
            field("Mode", "Kompatibilitas H.264/AAC" if video_mode == "compat" else "Kualitas MP4")
        field("Nama", name)
        field("Folder", str(output_dir))
        print()
        result = download_youtube(
            video,
            media_type=action,
            output_name=name,
            output_dir=output_dir,
            quality=quality,
            video_mode=video_mode,
        )
    except KeyboardInterrupt:
        print_brief_error("Unduhan YouTube dibatalkan.")
        return 130
    except (OSError, RuntimeError, ValueError, TypeError) as ex:
        print_brief_error(str(ex))
        return 2

    print_success("Unduhan YouTube selesai")
    field("Disimpan di", str(result))
    return 0


def _show_video(video: YouTubeVideo) -> None:
    section("VIDEO YOUTUBE TERDETEKSI")
    field("Judul", video.title)
    field("ID video", video.video_id or "tidak tersedia")
    if video.duration_seconds is not None:
        minutes, seconds = divmod(video.duration_seconds, 60)
        field("Durasi", f"{minutes}:{seconds:02d}")
    if video.available_heights:
        field("Resolusi", ", ".join(f"{height}p" for height in video.available_heights))
    field("Thumbnail", "tersedia" if video.video_id else "tidak terdeteksi")
    field("Engine", "Downloader YouTube khusus")


def _choose_media() -> str | None:
    section("PILIH FORMAT")
    field("1 · Video", "MP4; pilih resolusi dan mode kualitas/kompatibilitas")
    field("2 · Musik", "Ekstrak audio terbaik menjadi MP3")
    field("3 · Gambar", "Ambil thumbnail terbaik dan simpan sebagai JPG")
    field("0 / q", "Batalkan unduhan")
    choice = prompt_text("Pilihan [1] › ").strip().lower() or "1"
    return {"1": "video", "2": "audio", "3": "thumbnail"}.get(choice)


def _choose_quality(video: YouTubeVideo) -> int | None:
    section("KUALITAS VIDEO")
    field("1", "360p · ukuran lebih kecil")
    field("2", "480p · standar")
    field("3", "720p · HD (default)")
    if video.available_heights:
        field("Tersedia", ", ".join(f"{height}p" for height in video.available_heights))
    choice = prompt_text("Pilihan [3] › ").strip() or "3"
    qualities = {"1": 360, "2": 480, "3": 720}
    if choice not in qualities:
        raise ValueError("Pilih kualitas 1, 2, atau 3.")
    return qualities[choice]


def _choose_video_mode() -> str:
    section("MODE VIDEO MP4")
    field("1", "Kompatibilitas · encode H.264 + AAC, cocok untuk banyak perangkat (perlu ffmpeg)")
    field("2", "Kualitas · prioritaskan stream MP4 terbaik, proses lebih cepat")
    choice = prompt_text("Pilihan [1] › ").strip() or "1"
    if choice not in {"1", "2"}:
        raise ValueError("Pilih mode 1 atau 2.")
    return "compat" if choice == "1" else "quality"


def _choose_name(default_title: str) -> str:
    custom = prompt_text("Ubah nama file? [y/N] › ").strip().lower()
    if custom not in {"y", "yes", "ya"}:
        return default_title
    name = prompt_text("Nama file baru (tanpa ekstensi) › ").strip()
    return name or default_title


def _quality_label(quality: int | None) -> str:
    return f"Maksimum {quality}p" if quality else "Terbaik yang tersedia"


def print_help() -> None:
    print_info("Downloader YouTube · video dan musik")
    section("PENGGUNAAN")
    field("Interaktif", "toolkit download --yt")
    field("Dengan URL", "toolkit download --yt https://youtu.be/VIDEO_ID")
    section("FLOW")
    field("1", "Baca judul, durasi, dan resolusi video YouTube.")
    field("2", "Pilih MP4, MP3, atau thumbnail JPG; tentukan kualitas/mode MP4.")
    field("3", "Pilih nama dan folder tujuan. Enter memakai default.")
    field("Mode MP4", "Kompatibilitas H.264/AAC atau kualitas MP4.")
    field("Progress", "Bar transfer, ukuran terunduh/total, kecepatan, dan ETA.")
    field("Folder video", "~/Videos/ai-astnt_media")
    field("Folder musik", "~/Music/ai-astnt_audio")
    field("Folder gambar", "~/Pictures/ai-astnt_thumbnails")
