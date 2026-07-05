# Peta Fitur XRAY

## OSINT

- `xray osint ip <address>`: validasi IP dengan `ipaddress`, lalu menambahkan geolokasi publik jika tersedia.
- `xray osint domain <domain>`: ringkasan DNS dan WHOIS saat tersedia.
- `xray osint email <email>`: metadata syntax/domain; lookup HIBP hanya jika API key dikonfigurasi.
- `xray osint web <url>`: inspeksi ringan header HTTP dan petunjuk security header.
- `xray osint phone <number>`: parsing lokal dengan libphonenumber, carrier, region, validitas.

## File

- `xray file hash <file>`: MD5, SHA1, SHA256 dengan pembacaan streaming.
- `xray file strings <file>`: string terbaca dari bytes dengan batas pembacaan.
- `xray file entropy <file>`: Shannon entropy dengan batas analisis.
- `xray file analyze <file>`: tipe statis, SHA256, entropy, contoh strings, ketersediaan tool opsional.

## Steg

- `xray steg meta <file>`: format image, dimensi, metadata PIL, EXIF saat tersedia.
- `xray steg detect <file>`: statistik LSB dan probe aman `stegano`.
- `xray steg extract <file>`: ekstraksi teks LSB secara aman.
- `xray steg embed <file> <message>`: menulis file output baru dan tidak pernah overwrite file sumber.

## Net

- `xray net lookup <domain/ip>`: ringkasan resolver dan reverse lookup.
- `xray net trace <host>`: wrapper traceroute yang dibatasi.
- `xray net scan <host>`: cek socket satu host pada sedikit port umum.
- `xray net arp`: snapshot tabel ARP/neighbour lokal saja.
- `xray net monitor`: snapshot counter interface lokal saja.
