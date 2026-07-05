# XRAY Terminal Framework

XRAY adalah command investigasi terminal modular untuk belajar etis, latihan CTF, analisis file lokal, OSINT publik, dan inspeksi defensif pada sistem yang dimiliki atau sudah diizinkan.

Bentuk command:

```bash
xray [module] [subcommand] [target] [--options]
```

Modul v1:

- `osint`: IP publik, domain, kesiapan email, header web, metadata nomor telepon.
- `file`: analisis file statis, hash, strings, entropy.
- `steg`: metadata image, deteksi LSB, workflow extract/embed yang aman.
- `net`: lookup konservatif, traceroute wrapper, scan port umum untuk satu host, snapshot ARP/interface lokal.

Flag global:

- `--pretty`
- `--export [path]`
- `--export-format json|txt`
- `--ai`

`--ai` selalu eksplisit. XRAY selalu menjalankan scanner inti lebih dulu, lalu AI hanya dipakai untuk membantu menginterpretasikan hasil.
