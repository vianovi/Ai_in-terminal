from __future__ import annotations

from typing import Any
from system_logic.commands.toolkit.presentation import field, section
from system_logic.terminal.ansi import print_brief_error, print_info


def _prog_name() -> str:
    return "toolkit"


def print_help() -> None:
    prog = _prog_name()
    print_info("Toolkit · media, file, dan dokumen")
    section("PERINTAH")
    print(f"  {prog} download [url]")
    print(f'  {prog} convert ["file atau folder"]')
    print(f'  {prog} image ["gambar" ...]')
    print(f"  {prog} media [url]")
    print(f"  {prog} --help        Tampilkan bantuan ini")
    section("YANG BISA DILAKUKAN")
    print("  download  File langsung atau media dari URL; nama dan folder ditanyakan.")
    print("  convert   Gambar → PDF, merge/split PDF, OCR lokal, dan PDF → Word.")
    print("  image     Enhance, restorasi, edit, atau gambar baru lewat API 9Router (online).")
    print("  media     Downloader universal untuk media; thumbnail tersedia untuk YouTube.")
    print("  --yt      Mode khusus YouTube MP4/MP3, terpisah dari universal.")
    section("DEFAULT OUTPUT")
    print("  File umum  ~/Downloads/ai-astnt_downloads")
    print("  Video      ~/Videos/ai-astnt_media")
    print("  Audio      ~/Music/ai-astnt_audio")
    print("  Gambar     ~/Pictures/ai-astnt_images (thumbnail: ai-astnt_thumbnails)")
    print("  Dokumen    ~/Documents/ai-astnt_documents")
    print("\n  Gunakan -h/--help setelah subcommand untuk detailnya.")


def print_download_help() -> None:
    prog = _prog_name()
    print_info("toolkit download · unduh file atau media dari URL")
    section("CONTOH")
    field("Interaktif", f"{prog} download")
    field("Dengan URL", f"{prog} download https://contoh.com/file.zip")
    section("ALUR")
    field("1", "Sumber diperiksa; nama, jenis, dan ukuran ditampilkan bila tersedia.")
    field("2", "Pilih/konfirmasi konten. URL halaman media akan menampilkan opsi video/audio.")
    field("3", "Tentukan kualitas, nama, dan folder; tekan Enter untuk nilai default.")
    field("Host khusus", "GoFile dan MixDrop memakai gallery-dl jika tersedia.")
    section("DEFAULT DAN FITUR")
    field("Folder", "~/Downloads/ai-astnt_downloads; otomatis ikut kategori file bila dikenali")
    field("Unduhan", "Progress, kecepatan, estimasi waktu, retry, dan resume bila server mendukung.")


def print_inspect_help() -> None:
    prog = _prog_name()
    print_info("toolkit inspect - Memeriksa URL & Sertifikat SSL")
    section("PENGGUNAAN")
    field("Command", f"{prog} inspect <url>")
    section("INFORMASI YANG DITAMPILKAN")
    field("HTTP", "Status respons dan alasan status")
    field("Konten", "Jenis konten dan ukuran yang diinformasikan server")
    field("Redirect", "URL akhir setelah pengalihan")
    field("TLS", "Status sertifikat, domain, penerbit, masa berlaku, dan cipher")


def print_speedtest_help() -> None:
    prog = _prog_name()
    print_info("toolkit speedtest - Uji Kecepatan Koneksi & Latensi")
    section("PENGGUNAAN")
    field("Command", f"{prog} speedtest")
    section("HASIL")
    field("Latensi", "Waktu koneksi ke dua CDN publik")
    field("Kecepatan", "Sampel unduhan singkat dalam Mbps dan MB/s")
    field("Ringkasan", "Rata-rata latensi, kecepatan puncak, dan penilaian")
