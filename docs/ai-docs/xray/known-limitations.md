# XRAY Known Limitations

- Public OSINT lookups depend on network availability and third-party service behavior.
- HIBP breach lookup requires `HIBP_API_KEY`; without it, XRAY reports readiness only.
- Spam reputation for phone numbers is not implemented in v1 because it requires a dedicated provider and clear abuse controls.
- `binwalk` is detected but not run by default in v1.
- LSB steganography detection is heuristic and not proof of hidden content.
- Network scan is intentionally limited to single-host/common-port checks.
- `net monitor` is a snapshot of local counters, not packet capture.
- AI interpretation requires a configured Gemini API key and supported XRAY provider.
