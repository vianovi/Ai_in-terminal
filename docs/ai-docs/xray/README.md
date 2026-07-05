# XRAY Terminal Framework

XRAY is a modular terminal investigation command for ethical learning, CTF practice, local file analysis, public OSINT, and defensive inspection of owned or authorized systems.

Command shape:

```bash
xray [module] [subcommand] [target] [--options]
```

Available v1 modules:

- `osint`: public IP, domain, email readiness, web headers, phone metadata.
- `file`: static file analysis, hashes, strings, entropy.
- `steg`: image metadata, LSB detection, safe extract/embed workflows.
- `net`: conservative lookup, traceroute wrapper, single-host common-port scan, local ARP/interface snapshots.

Global flags:

- `--pretty`
- `--export [path]`
- `--export-format json|txt`
- `--ai`

`--ai` is explicit only. XRAY always runs the core scanner first and uses AI only to interpret the result afterward.
