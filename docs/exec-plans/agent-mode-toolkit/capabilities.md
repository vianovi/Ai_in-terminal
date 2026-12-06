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

## Toolkit Image · API 9Router

`toolkit image` adalah subcommand, bukan root command keenam. Implementasi di
[`image_command.py`](../../../system_logic/commands/toolkit/image_command.py)
dan backend khusus [`api_image.py`](../../../system_logic/backends/api_image.py).
Tidak memakai provider teks `ask`, tidak mengubah foto ijazah/remove_bg, dan
belum didaftarkan sebagai capability Agent Mode.

```sh
toolkit image
toolkit image "foto lama.jpg"
toolkit image "depan.png" "samping.webp" --model "provider/model"
toolkit image "foto.jpg" --prompt "Pulihkan warna tanpa mengubah wajah"
toolkit image --help
```

Path relatif dicari dari direktori aktif. Tanpa argumen, masukkan path satu per
input; Enter tanpa referensi memilih generasi gambar baru. Wizard menampilkan
nama/format/dimensi/ukuran sumber, mode enhance setia atau edit kreatif, prompt,
katalog model, nama/folder hasil, lalu konfirmasi kirim. Nama mengikuti gambar
pertama; default hasil di `~/Pictures/ai-astnt_images`. Nama bentrok diberi nomor,
bukan menimpa sumber. Enhance memakai instruksi preservasi wajah, tulisan, logo,
geometri, dan komposisi, **bukan jaminan pixel-perfect atau upscale dengan ukuran
tertentu**. Model generatif tetap dapat mengubah detail.

Gabungkan blok berikut ke `~/.config/ai-term/config.json` (jangan menimpa blok
lain). URL ini hanya contoh; isi dengan server 9Router milik pengguna:

```json
{
  "image": {
    "base_url": "http://localhost:20128",
    "model": "",
    "api_key_env": "NINEROUTER_KEY",
    "timeout_seconds": 300
  }
}
```

`NINEROUTER_URL` pada environment mengungguli `base_url`. API key hanya dibaca
dari environment bernama `api_key_env` (default `NINEROUTER_KEY`); aplikasi tidak
membaca file `.env`. Autentikasi boleh kosong jika router tidak mewajibkannya.
Router jarak jauh wajib HTTPS; HTTP hanya untuk localhost/loopback. Model dari
`--model` mengungguli config; bila kosong, pilih dari katalog. Konfigurasi
provider/model teks tetap terpisah dan tidak dijadikan fallback.

Kontrak berdasarkan [API gambar 9Router](https://github.com/decolua/9router/blob/master/skills/9router-image/SKILL.md)
dan [metadata model](https://github.com/decolua/9router/blob/master/src/app/api/v1/models/info/route.js):

- GET `/v1/models/image`: katalog model gambar, tanpa upload prompt/gambar.
- GET `/v1/models/info?id=...&kind=image`: periksa endpoint dan capabilities.
- POST `/v1/images/generations`, `Accept: application/json`,
  `response_format: b64_json`. Untuk edit, 9Router menerima `image` berupa data
  URL atau `images` berupa array string data URL. Tidak memakai endpoint chat
  teks dan tidak mengirim path/nama lokal sebagai teks lampiran.
- Referensi membutuhkan capability `edit`; beberapa referensi membutuhkan
  `multiImage`. Metadata yang tidak menyatakan kemampuan edit ditolak sebelum
  upload, meskipun provider mungkin mendukungnya pada versi lain.

**Privasi:** prompt dan isi file (termasuk metadata tertanam) dikirim ke
9Router/provider hanya setelah pengguna memilih `1 Kirim dan proses`. Ini tidak
lokal seperti OCR/convert. Kuota/biaya mengikuti provider; tidak ada retry POST
otomatis. Ctrl-C menghentikan penantian, tetapi tidak menjamin pembatalan job
yang sudah diterima provider. Kredensial dan body error server tidak dicetak;
redirect HTTP ditolak agar kredensial/lampiran tidak diteruskan ke host lain.

Batas awal: PNG/JPEG/WebP statis, 8 referensi, 20 MiB/file, total 40 MiB,
40 megapiksel/gambar. Hasil harus `data[].b64_json` atau data URL di `data[].url`;
URL HTTP(S) hasil tidak diunduh otomatis. Maksimal respons JSON 64 MiB dan
8 gambar hasil. Ekstensi file mengikuti format gambar yang benar-benar
terdekode. Tidak membutuhkan dependency baru di luar Pillow yang sudah ada.

Verifikasi menggunakan gambar fixture nyata dan transport HTTP palsu pada
[`test_toolkit_image.py`](../../../tests/test_toolkit_image.py), termasuk alur
interaktif sampai file tersimpan, tanpa prompt/kredensial ke provider nyata.
Kompatibilitas dengan instance/versi 9Router pengguna tetap perlu uji berizin.
