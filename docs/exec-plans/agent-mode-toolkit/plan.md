# Agent Mode and Toolkit rebuild

## Tujuan

`cmd` tetap mendukung pembuatan satu shell command seperti sekarang, sekaligus
mendapat mode percakapan Agent yang dapat memakai kapabilitas internal yang
terdaftar. Agent tidak mendapat akses shell bebas. Setiap pemanggilan kapabilitas
ditampilkan beserta argumennya dan menunggu persetujuan pengguna; pengguna dapat
mengarahkan ulang lewat `user>` atau menginterupsi sesi. Provider mengikuti
config global, tetapi Agent Mode hanya berjalan lewat API dan tidak diam-diam
fallback ke Ollama.

Toolkit direncanakan sebagai kapabilitas lokal/non-AI: media downloader dengan
dukungan `--yt` dan unduh thumbnail, konversi kumpulan format gambar ke PDF,
merge/split PDF, OCR lokal, serta PDF ke DOCX. Nama sumber dan folder
`~/Downloads/ai-astnt_{category}/` menjadi default yang dapat diubah setelah
input utama. Tidak ada file pengguna yang dikirim ke provider AI.

## Tahapan

1. **Kontrak dan registry** — definisikan protokol Agent, model respons,
   registry kapabilitas bertipe, validasi argumen, dan tes tanpa jaringan.
2. **Sesi Agent di `cmd`** — routing API dari config, tampilan proposal,
   persetujuan/perubahan instruksi/interupsi, memori hanya selama sesi, serta
   pemisahan tegas dari shell runner yang lama.
3. **Kapabilitas awal** — adaptor XRAY file hash/entropy yang read-only;
   lanjutkan command internal setelah masing-masing diaudit. Aksi selalu minta
   persetujuan dan hasil yang dikirim kembali ke provider ditandai di UI.
4. **Toolkit media/dokumen** — audit prototype downloader eksternal, bangun
   modul konversi dan operasi PDF lokal, lalu expose melalui registry.
5. **Verifikasi & dokumentasi** — suite penuh, mypy, compileall, smoke help,
   audit perubahan path/data, dan dokumentasi katalog kapabilitas di
   [`capabilities.md`](./capabilities.md).

Setiap tahap divalidasi sebelum tahap berikutnya. Perubahan setelah checkpoint
`c70f74f` tetap uncommitted sesuai permintaan.

## Batas keselamatan

- Tidak menjalankan API nyata atau mengirim kredensial/prompt saat tes.
- Tidak ada eksekusi shell arbitrary dari Agent.
- Registry hanya mengekspos handler eksplisit; persetujuan diberikan per aksi.
- OCR dan konversi dokumen berjalan lokal; input dokumen tidak dimasukkan ke
  konteks AI kecuali pengguna secara eksplisit meminta interpretasi kontennya.
- Registry dan dokumentasi adalah sumber katalog, bukan hard-coded prompt list
  yang harus disinkronkan manual.
