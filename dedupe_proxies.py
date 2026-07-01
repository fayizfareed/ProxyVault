#!/usr/bin/env python3
"""
Deduplicate proxy files within each protocol's NotTested folder.
- Removes duplicates within each file
- Removes duplicates across files (keeps first occurrence)
- Processes in memory-efficient chunks
"""

import os
import sys
from pathlib import Path

# Configuration
BASE_DIR = Path("/Volumes/FM/Tools/ProxyTester/proxies")
PROTOCOLS = ["http", "https", "socks4", "socks5", "other"]
def dedupe_protocol(protocol: str):
    nottested_dir = BASE_DIR / protocol / "NotTested"
    if not nottested_dir.exists():
        print(f"  [{protocol}] NotTested folder not found, skipping")
        return

    # Get all .txt files sorted by name (01.txt, 02.txt, etc.)
    files = sorted(nottested_dir.glob("*.txt"))
    if not files:
        print(f"  [{protocol}] No .txt files found")
        return

    print(f"\n[{protocol}] Processing {len(files)} files...")

    # Track all seen proxies globally for this protocol
    seen = set()
    total_input = 0
    total_output = 0
    total_removed = 0

    for file_path in files:
        print(f"  [{protocol}] Processing {file_path.name}...", end=" ", flush=True)

        # Read current file
        with open(file_path, 'r') as f:
            lines = [line.strip() for line in f if line.strip()]

        original_count = len(lines)
        total_input += original_count

        # Filter: keep only proxies not seen before
        unique_lines = []
        for line in lines:
            if line not in seen:
                seen.add(line)
                unique_lines.append(line)

        new_count = len(unique_lines)
        removed = original_count - new_count
        total_output += new_count
        total_removed += removed

        # Write back deduplicated file
        with open(file_path, 'w') as f:
            f.write('\n'.join(unique_lines))
            if unique_lines:
                f.write('\n')

        print(f"done ({original_count:,} -> {new_count:,}, removed {removed:,})")

    print(f"  [{protocol}] SUMMARY: {total_input:,} total -> {total_output:,} unique, {total_removed:,} duplicates removed")
    print(f"  [{protocol}] Unique proxies across all files: {len(seen):,}")

def main():
    print("=" * 60)
    print("PROXY DEDUPLICATION STARTED")
    print("=" * 60)

    for protocol in PROTOCOLS:
        dedupe_protocol(protocol)

    print("\n" + "=" * 60)
    print("ALL DONE!")
    print("=" * 60)

if __name__ == "__main__":
    main()