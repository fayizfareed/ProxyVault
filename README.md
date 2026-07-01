# ProxyVault

A massive, curated collection of free proxies for developers — **20M+ proxies** across HTTP, HTTPS, SOCKS4, SOCKS5, and modern protocols (VMess, VLESS, WireGuard, Trojan, Shadowsocks, Hysteria2).

Organized by protocol, deduplicated, with a built-in QC tester to verify working proxies.

## What's Inside

| Protocol | Est. Proxies | Status |
|----------|-------------|--------|
| HTTP | ~7.5M | NotTested + Working |
| HTTPS | ~3.3M | NotTested + Working |
| SOCKS4 | ~3.7M | NotTested + Working |
| SOCKS5 | ~4.5M | NotTested + Working |
| Other (VMess, VLESS, WireGuard, etc.) | ~640K | NotTested + Working |
| **Total** | **~19.7M** | |

All proxies sourced from public GitHub repos, API endpoints, and proxy aggregators. Sources documented in [`all_sources.txt`](all_sources.txt).

## Directory Structure

```
ProxyVault/
├── proxy_tester.py           # QC tool: test & verify proxies
├── dedupe_proxies.py         # Maintenance: remove duplicates
├── all_sources.txt           # All source URLs (attribution)
├── proxies/                  # THE COLLECTION (use this)
│    ├── http/
│    │   ├── NotTested/        # Raw collected proxies (*.txt)
│    │   └── Working/          # Verified working (*.txt, same filenames)
│    ├── https/
│    ├── socks4/
│    ├── socks5/
│    └── other/                # VMess, VLESS, WireGuard, Trojan, SS, Hysteria2
└── tools/                    # Legacy/original scripts
     ├── app.py
     ├── app_socks4.py
     ├── app_socks5.py
     ├── instructions.txt
     ├── url.txt
     └── combined_repos.html
```

## Quick Start

```bash
# Install dependencies
pip install requests "requests[socks]"

# Test ALL protocols — working proxies end up in Working/ folders
python proxy_tester.py

# Test a single protocol only
python proxy_tester.py --protocol http

# Fewer workers (lower CPU / RAM usage)
python proxy_tester.py --workers 30

# Shorter timeout per proxy
python proxy_tester.py --timeout 5

# Reset everything — clear Working/ folders + checkpoints, start fresh
python proxy_tester.py --reset
```

## How It Works

### Testing Flow

1. Iterates through every protocol folder: `http`, `https`, `socks4`, `socks5`, `other`
2. For each protocol, reads every `.txt` file in `NotTested/` (e.g., `01.txt`, `02.txt`)
3. Streams lines **one at a time** — never loads the full file into memory
4. Tests each proxy against `https://httpbin.org/headers` using 50 concurrent worker threads (default)
5. If the proxy works, it's appended to `Working/<same_filename>.txt`

### Per-File Resume

Each `.txt` file tracks its own line number independently.

- If you **interrupt with Ctrl+C** mid-way (e.g., at record 100 of `01.txt`), the next run starts from line 100 — not from the beginning
- Checkpoint is auto-saved every **2 seconds**, so even a crash preserves recent progress
- To start over: `python proxy_tester.py --reset` (this clears checkpoints AND Working/ folders)

**Example:**
```bash
# First run — starts at 0, stops at record 100 of 01.txt (Ctrl+C)
python proxy_tester.py

# Resume from where it left off
python proxy_tester.py          # starts 01.txt at record 100

# Start completely fresh
python proxy_tester.py --reset   # clears everything
python proxy_tester.py           # now starts from line 0
```

### Low Memory Usage

Proxies are streamed line-by-line via Python's lazy file iteration. Even a **15 MB+ file** uses minimal RAM — no other process on your system is blocked. The task queue is bounded to `workers * 4` items, providing natural backpressure so memory never balloons.

## Proxy Tester Options

| Option | Default | Description |
|--------|---------|-------------|
| `--protocol` | `all` | `http`, `https`, `socks4`, `socks5`, `other`, or `all` (test everything) |
| `--timeout` | `8` | Seconds to wait per proxy test |
| `--workers` | `50` | Number of concurrent worker threads |
| `--reset` | — | **Only clears** Working/ folders and checkpoints. Does NOT start testing. |

## Proxy Line Formats

The collection supports multiple proxy formats per line:

| Format | Example | Description |
|--------|---------|-------------|
| **Anonymous** | `192.168.1.1:8080` | Standard IP:PORT |
| **Basic Auth** | `user:pass@192.168.1.1:8080` | Username/password before `@` |
| **Full URL** | `http://user:pass@192.168.1.1:8080` | Complete with protocol |

**All formats work in NotTested files and are preserved in Working files.**

## Using the Proxies

**The product is the `proxies/` folder.** No testing required if you trust the sources.

```bash
# Get all working HTTP proxies (one per line)
cat proxies/http/Working/*.txt > my_http_proxies.txt

# Get all SOCKS5 working proxies
cat proxies/socks5/Working/*.txt > my_socks5_proxies.txt

# In your code (Python example):
import requests

for proxy in open("proxies/http/Working/01.txt").read().strip().split('\n')[:10]:
    try:
        r = requests.get(
            "http://httpbin.org/ip",
            proxies={"http": f"http://{proxy}", "https": f"http://{proxy}"},
            timeout=5,
        )
        print(proxy, r.json())
    except Exception as e:
        print(f"{proxy} failed: {e}")
```

## Maintenance

```bash
# Deduplicate NotTested files (removes duplicates within and across files)
python dedupe_proxies.py
```

## Contributing

1. Add new proxy sources to `all_sources.txt`
2. Run `proxy_tester.py` to verify working proxies
3. Working proxies end up in `proxies/*/Working/` — submit PR with updated folders

## License

MIT License — free to use, modify, distribute.

**Attribution:** Proxy sources listed in [`all_sources.txt`](all_sources.txt). Please respect original source licenses.
