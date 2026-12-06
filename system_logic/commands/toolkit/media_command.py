"""Interactive UX for universal media downloads and YouTube-focused mode."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from system_logic.commands.toolkit.documents import default_output_dir
from system_logic.commands.toolkit.media import download_media, inspect_media
from system_logic.commands.toolkit.presentation import field, section
from system_logic.terminal.ansi import (
    print_brief_error,
    print_info,
    print_success,
    prompt_text,
)


def handle(argv: list[str], _cfg: dict[str, Any], *, youtube_only: bool = False) -> int:
    rest: list[str] = []
    for arg in argv:
        if arg == "--yt":
            youtube_only = True
        elif arg in ("-h", "--help", "help"):
            print_help()
            return 0
        elif arg.startswith("-"):
            print_brief_error(f"Opsi tidak dikenal: {arg}")
            return 2
        else:
            rest.append(arg)
    if len(rest) > 1:
        print_brief_error("Masukkan satu URL media untuk setiap sesi unduhan.")
        return 2
    try:
        url = rest[0] if rest else prompt_text("Tempel URL video › ").strip()
        if not url:
            print_info("Dibatalkan; URL belum diisi.")
            return 0
        info = inspect_media(url, youtube_only=youtube_only)
        section("SUMBER TERDETEKSI")
        field("Judul", info.title)
        field("Platform", info.extractor)
        youtube_source = "youtube" in info.extractor.lower()
        if info.duration_seconds is not None:
            minutes, seconds = divmod(info.duration_seconds, 60)
            field("Durasi", f"{minutes}:{seconds:02d}")
        if info.available_heights:
            field("Resolusi", ", ".join(f"{height}p" for height in info.available_heights))
        field("Thumbnail", "tersedia" if info.thumbnail_url else "tidak terdeteksi")

        section("PILIH JENIS UNDUHAN")
        print("  1  Video   Simpan video; kualitas dapat dipilih")
        print("  2  Audio   Ekstrak audio menjadi MP3")
        if youtube_only or youtube_source:
            print("  3  Gambar  Simpan thumbnail YouTube")
        print()
        action_choice = prompt_text("Pilihan [1] › ").strip() or "1"
        action_map = {"1": "video", "2": "audio"}
        if youtube_only or youtube_source:
            action_map["3"] = "thumbnail"
        action = action_map.get(action_choice)
        if not action:
            print_info("Dibatalkan; pilihan tidak valid.")
            return 0

        quality: int | None = None
        if action == "video":
            quality_text = prompt_text("Batas resolusi (Enter = terbaik yang tersedia) › ").strip().lower()
            if quality_text:
                quality_text = quality_text.removesuffix("p")
                quality = int(quality_text)

        category = {"video": "media", "audio": "audio", "thumbnail": "thumbnails"}[action]
        default_name = info.title
        default_dir = default_output_dir(category)
        section("PENGATURAN OUTPUT")
        field("Nama default", default_name)
        field("Folder default", str(default_dir))
        output_name = prompt_text("Nama baru (Enter = gunakan judul sumber) › ").strip() or None
        location = prompt_text("Folder lain (Enter = gunakan folder default) › ").strip()
        output_dir = Path(location).expanduser() if location else default_dir
        chosen_name = output_name or default_name
        section("RINGKASAN")
        field("Aksi", {"video": "Video", "audio": "Audio MP3", "thumbnail": "Thumbnail"}[action])
        field("Kualitas", f"maks. {quality}p" if quality else "terbaik yang tersedia" if action == "video" else "default")
        field("Nama", chosen_name)
        field("Lokasi", str(output_dir))
        print()
        result = download_media(
            url,
            action=action,
            output_dir=output_dir,
            output_name=output_name,
            quality=quality,
            youtube_only=youtube_only,
            allow_thumbnail=youtube_source,
        )
    except KeyboardInterrupt:
        print_brief_error("Unduhan dibatalkan")
        return 130
    except (OSError, RuntimeError, ValueError, TypeError) as ex:
        print_brief_error(str(ex))
        return 2
    saved_path = result.get("output") or result["output_dir"]
    print_success("Unduhan selesai")
    field("Disimpan di", saved_path)
    return 0


def print_help() -> None:
    print_info("Toolkit Media Downloader")
    section("PENGGUNAAN")
    field("Universal", "toolkit media [URL] · sumber yang didukung yt-dlp")
    field("YouTube", "toolkit download --yt [URL] · downloader khusus MP4/MP3")
    field("Thumbnail", "Tersedia di toolkit media untuk sumber YouTube")
    section("ALUR")
    field("URL", "Tempel setelah command atau masukkan saat diminta.")
    field("Pilihan", "Tentukan video/audio, kualitas, nama, dan folder setelah sumber dibaca.")
    field("Catatan", "Unduh konten yang kamu miliki atau diizinkan untuk diunduh.")
