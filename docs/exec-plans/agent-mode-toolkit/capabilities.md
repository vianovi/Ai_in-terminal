# Katalog Agent dan Toolkit

## Agent Mode

`cmd` memilih `command` atau `agent` dari respons API berdasarkan maksud
permintaan. Mode biasa tetap memakai safety policy dan shell runner yang lama.
Agent hanya mengenal nama dan schema capability dari
[`capabilities.py`](../../../system_logic/commands/cmd/agent/capabilities.py)
dan registry memvalidasi setiap field sebelum handler berjalan.

Setiap tool call ditampilkan, lalu menunggu `user>` dengan jawaban `setuju` /
`jalankan`; arahan bebas dikirim kembali ke model dan tidak mengeksekusi aksi.
`interupsi` menghentikan sesi. Sesi dan hasil operation tidak disimpan ke memory
persisten. Hasil/tool metadata yang dikembalikan kepada model dikirim ke API
provider aktif, dan UI memberi peringatan sebelum persetujuan.

| Capability | Perilaku |
| --- | --- |
| `toolkit.download_media` | yt-dlp video/audio; thumbnail dalam mode YouTube, output bisa dikustomisasi. |
| `toolkit.images_to_pdf` | Satu gambar atau gambar satu folder → satu PDF lokal. |
| `toolkit.merge_pdfs` | Merge beberapa PDF atau PDF satu folder, urut nama file. |
| `toolkit.ocr_pdf` | Render halaman lalu OCR Tesseract lokal; output PDF searchable. |
| `toolkit.pdf_to_docx` | PDF→DOCX lokal dengan dependency `pdf2docx`. |
| `toolkit.split_pdf` | Satu output PDF per halaman. |
| `xray.file.hash`, `xray.file.entropy` | Analisis lokal tanpa mengubah file. |

Capability yang mengubah file/menjangkau internet selalu memerlukan persetujuan.
Agent tidak punya `shell.run`. Isi dokumen tidak dibaca atau dikirim ke model oleh
handler OCR/konversi; hasil yang dikembalikan hanya status dan path.

## Toolkit Media & Dokumen

Perintah interaktif: `toolkit media [--yt] [URL]` dan `toolkit convert`.
Nama output mengikuti judul/nama sumber secara default; setelah sumber terbaca,
pengguna dapat mengubah nama dan folder. Folder default berada di
`~/Downloads/ai-astnt_{category}/`.

Downloader memakai yt-dlp, mendukung extractor yang tersedia di versi yt-dlp
terpasang, audio MP3 (ffmpeg), kualitas video, dan thumbnail YouTube. `--yt`
memvalidasi sumber YouTube serta membuka opsi thumbnail. Gunakan hanya untuk
konten yang berhak diunduh.

Operasi PDF berjalan tanpa upload. Gambar→PDF memakai Pillow; merge/split
memerlukan Poppler (`pdfunite`, `pdfseparate`). OCR memakai OCRmyPDF jika
tersedia (rotate/deskew, satu job), dengan fallback Poppler (`pdfinfo`,
`pdftoppm`, `pdfunite`) + Tesseract. DOCX memerlukan package Python `pdf2docx`;
opsi OCR-first menjalankan engine lokal sebelum konversi. OCR dibatasi 200
halaman per input; fallback memproses satu halaman OCR pada satu waktu.

Rujukan upstream: [Pillow Image.save](https://pillow.readthedocs.io/en/stable/reference/Image.html),
[OCRmyPDF installation/dependencies](https://github.com/ocrmypdf/OCRmyPDF/blob/main/docs/installation.md)
(kebutuhan Tesseract/Poppler serupa untuk pipeline lokal ini).
