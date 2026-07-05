# XRAY Feature Map

## OSINT

- `xray osint ip <address>`: validates IP with `ipaddress`, adds public geolocation when possible.
- `xray osint domain <domain>`: DNS records and WHOIS summary when available.
- `xray osint email <email>`: syntax/domain metadata; HIBP lookup only when configured.
- `xray osint web <url>`: light HTTP header inspection and security-header hints.
- `xray osint phone <number>`: local libphonenumber parsing, carrier, region, validity.

## File

- `xray file hash <file>`: MD5, SHA1, SHA256 via streaming reads.
- `xray file strings <file>`: readable strings from bytes with bounded reads.
- `xray file entropy <file>`: Shannon entropy with bounded analysis.
- `xray file analyze <file>`: static type, SHA256, entropy, strings sample, optional tool availability.

## Steg

- `xray steg meta <file>`: image format, dimensions, PIL metadata, EXIF when available.
- `xray steg detect <file>`: LSB statistics and safe `stegano` reveal probe.
- `xray steg extract <file>`: safe LSB text extraction.
- `xray steg embed <file> <message>`: writes a new output file and never overwrites the source.

## Net

- `xray net lookup <domain/ip>`: resolver and reverse lookup summary.
- `xray net trace <host>`: bounded traceroute wrapper.
- `xray net scan <host>`: single-host socket check against a small common-port set.
- `xray net arp`: local ARP/neighbour table snapshot only.
- `xray net monitor`: local interface counter snapshot only.
