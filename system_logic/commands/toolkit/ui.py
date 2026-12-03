from __future__ import annotations

import sys
from typing import Any
from system_logic.terminal.ansi import print_brief_error, print_info


def _prog_name() -> str:
    try:
        return sys.argv[0] or "./ai-term"
    except Exception:
        return "./ai-term"


def print_help() -> None:
    prog = _prog_name()
    print_info("ai-term toolkit - Media, Dokumen, dan Utilitas")
    print("\nPenggunaan:")
    print(f"  {prog} toolkit download <url> [--out <path>]")
    print(f"  {prog} toolkit convert")
    print(f"  {prog} toolkit media [--yt] [url]")
    print(f"  {prog} toolkit help")
    print("\nSubcommand:")
    print("  download  Mengunduh file dari URL dengan progress bar, resume support, & auto filename/extension.")
    print("  convert   Gambar→PDF, merge/split PDF, OCR lokal, dan PDF→Word.")
    print("  media     Unduh media universal; --yt menambah mode YouTube dan thumbnail.")
    print("  help      Menampilkan pesan bantuan ini.")
    print("\nOpsi:")
    print("  -h, --help    Menampilkan bantuan untuk perintah atau subcommand.")
    print("  --out <path>  Jalur file/direktori tujuan untuk menyimpan file yang diunduh.")
    print("  inspect/speedtest lama tetap tersedia untuk kompatibilitas, tetapi bukan menu Toolkit utama.")


def print_download_help() -> None:
    prog = _prog_name()
    print_info("ai-term toolkit download - Mengunduh File dari URL")
    print("\nPenggunaan:")
    print(f"  {prog} toolkit download <url> [--out <path>]")
    print("\nFitur:")
    print("  - Progress bar & indikator persentase, kecepatan (MB/s), serta estimasi sisa waktu (ETA).")
    print("  - Menikmati Resume Download (Range Request) jika koneksi terputus dan file parsial ada.")
    print("  - Deteksi nama file otomatis dari HTTP Content-Disposition atau URL path.")
    print("  - Penanganan error jaringan yang aman (timeout, invalid URL, HTTP error status).")


def print_inspect_help() -> None:
    prog = _prog_name()
    print_info("ai-term toolkit inspect - Memeriksa URL & Sertifikat SSL")
    print("\nPenggunaan:")
    print(f"  {prog} toolkit inspect <url>")
    print("\nFitur:")
    print("  - Menampilkan HTTP Response Code & Status Text.")
    print("  - Memeriksa Content-Type & Content-Length (ukuran file).")
    print("  - Melacak URL Pengalihan Akhir (Final Redirect URL).")
    print("  - Memeriksa Informasi Sertifikat SSL/TLS (Issuer, Subjek, Masa Berlaku, Sisa Hari).")


def print_speedtest_help() -> None:
    prog = _prog_name()
    print_info("ai-term toolkit speedtest - Uji Kecepatan Koneksi & Latensi")
    print("\nPenggunaan:")
    print(f"  {prog} toolkit speedtest")
    print("\nFitur:")
    print("  - Mengukur RTT Ping / Latensi ke target CDN publik (Cloudflare & Google).")
    print("  - Mengukur Kecepatan Download singkat (Mbps / MB/s).")
    print("  - Tampilan visual rapi berbasis terminal.")
