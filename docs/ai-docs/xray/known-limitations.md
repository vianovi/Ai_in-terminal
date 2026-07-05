# Limitasi XRAY

- Lookup OSINT publik bergantung pada ketersediaan jaringan dan perilaku layanan pihak ketiga.
- Lookup breach HIBP membutuhkan `HIBP_API_KEY`; tanpa key, XRAY hanya melaporkan kesiapan.
- Reputasi spam nomor telepon belum diimplementasikan di v1 karena butuh provider khusus dan review abuse control.
- `binwalk` hanya dideteksi, tidak dijalankan default di v1.
- Deteksi steganografi LSB bersifat heuristik dan bukan bukti pasti adanya hidden content.
- Scan jaringan sengaja dibatasi ke pengecekan satu host dan port umum.
- `net monitor` adalah snapshot counter lokal, bukan packet capture.
- Interpretasi AI membutuhkan API key Gemini dan provider XRAY yang didukung.
