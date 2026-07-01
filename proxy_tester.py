#!/usr/bin/env python3
"""
Resume-capable proxy tester.

- Tests every .txt file in proxies/<protocol>/NotTested/
- Working proxies are copied to the same filename under proxies/<protocol>/Working/
- Per-file checkpoint: if interrupted, resumes from where it left off
- --reset clears checkpoints and Working/ folders to start fresh

Usage:
    python proxy_tester.py                              # test all protocols
    python proxy_tester.py --protocol http              # test http only
    python proxy_tester.py --workers 30                 # fewer workers
    python proxy_tester.py --timeout 5                  # timeout per proxy
    python proxy_tester.py --reset                      # clear everything, start over
"""

import sys
import time
import json
import signal
import threading
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor


# ==================== CONFIGURATION ==========================================
BASE_DIR = Path(__file__).parent / "proxies"
CHECKPOINT_INTERVAL = 2  # seconds between auto-saving checkpoints while testing
# ===========================================================================

PROTOCOLS_ORDER = ["http", "https", "socks4", "socks5", "other"]

shut_down = threading.Event()  # set to True on KeyboardInterrupt / SIGTERM


# --------------- Signal handling ---------------------------------------------

def signal_handler(sig, frame):
    """Handle Ctrl+C gracefully."""
    print("\n\n[INFO] Interrupt received - finishing and saving checkpoints...")
    shut_down.set()


signal.signal(signal.SIGINT, signal_handler)
try:
    signal.signal(signal.SIGTERM, signal_handler)
except (OSError, AttributeError):
    pass  # Windows may not support SIGTERM handling


# --------------- Checkpoint helpers ------------------------------------------

def _checkpoint_path(protocol):
    return BASE_DIR / protocol / ".checkpoint.json"


def save_checkpoint(protocol, offsets):
    """Save per-file resume state to disk."""
    cp_path = _checkpoint_path(protocol)
    data = {"files": dict(offsets), "timestamp": time.time()}
    with open(cp_path, "w") as f:
        json.dump(data, f)


def load_checkpoint(protocol):
    """Load resume state. Returns dict mapping filename -> line number already tested."""
    cp_path = _checkpoint_path(protocol)
    if not cp_path.exists():
        return {}
    try:
        with open(cp_path, "r") as f:
            data = json.load(f)
        return {k: v for k, v in data.get("files", {}).items()}
    except (json.JSONDecodeError, KeyError):
        return {}


def clear_checkpoint(protocol):
    """Delete checkpoint file."""
    cp_path = _checkpoint_path(protocol)
    if cp_path.exists():
        cp_path.unlink()


# --------------- Core logic --------------------------------------------------

def test_proxy(proxy_line, protocol, timeout):
    """Return True if proxy works, False otherwise."""
    try:
        import requests
        sess = requests.Session()
        pfx = "socks5h" if "socks" in protocol else protocol
        resp = sess.get(
            "https://httpbin.org/headers",
            proxies={"http": f"{pfx}://{proxy_line}", "https": f"{pfx}://{proxy_line}"},
            timeout=timeout,
        )
        return resp.status_code == 200 and "headers" in resp.text
    except Exception:
        return False


def process_protocol(protocol, workers, timeout):
    """
    Test every .txt file in <proxies>/<protocol>/NotTested/.
    Working proxies get copied into <proxies>/<protocol>/Working/ with the same filename.
    Checkpoint is saved periodically so interruption resumes correctly.
    """
    nottested_dir = BASE_DIR / protocol / "NotTested"
    working_dir = BASE_DIR / protocol / "Working"

    if not nottested_dir.exists():
        print(f"[SKIP] {protocol}: NotTested/ folder does not exist.")
        return

    txt_files = sorted(nottested_dir.glob("*.txt"))
    if not txt_files:
        print(f"[SKIP] {protocol}: No .txt files found in NotTested/.")
        return

    working_dir.mkdir(parents=True, exist_ok=True)
    checkpoint = load_checkpoint(protocol)
    total_files = len(txt_files)

    print()
    print("=" * 60)
    print(f"Testing {protocol}: {total_files} file(s)")
    print(f"Workers: {workers}  Timeout: {timeout}s")
    print("=" * 60)
    print()

    lock = threading.Lock()

    # Stats tracked per-file: filename -> {"working": int, "failed": int}
    stats = {}
    for f in txt_files:
        stats[f.name] = {"working": 0, "failed": 0}

    # Per-file line counters (already tested) - used by checkpoint saving
    per_file_counters = {}  # filename -> next line index to hand off

    def worker():
        while True:
            item = task_queue.get()
            if item is None:
                break  # poison pill
            try:
                fname, line = item
                success = test_proxy(line, protocol, timeout)
                with lock:
                    if success:
                        stats[fname]["working"] += 1
                        # Append working proxy to the corresponding Working/ file
                        try:
                            out_path = working_dir / fname
                            with open(out_path, "a", encoding="utf-8") as out_f:
                                out_f.write(line + "\n")
                        except Exception:
                            pass  # silently skip if write fails
                    else:
                        stats[fname]["failed"] += 1
            except Exception as e:
                print(f"\n[ERROR] worker: {e}")
            finally:
                task_queue.task_done()

    # Bounded queue to prevent memory bloat - put() blocks when full (natural backpressure)
    max_q_size = workers * 4
    import queue as q_module
    task_queue = q_module.Queue(maxsize=max_q_size)

    executor = ThreadPoolExecutor(
        max_workers=workers,
        thread_name_prefix=f"{protocol}_w",
    )
    for _ in range(workers):
        executor.submit(worker)

    checkpoint_timer = [time.time()]  # mutable list for sharing across closures

    def maybe_checkpoint():
        """Save checkpoint every CHECKPOINT_INTERVAL seconds."""
        if time.time() - checkpoint_timer[0] >= CHECKPOINT_INTERVAL:
            with lock:
                cp_data = dict(per_file_counters)
            save_checkpoint(protocol, cp_data)
            checkpoint_timer[0] = time.time()

    start_time = time.time()

    for fi, filepath in enumerate(txt_files):
        if shut_down.is_set():
            print(f"\n[INFO] Stopping before file {fi + 1}/{total_files}.")
            break

        fname = filepath.name
        cp_offset = checkpoint.get(fname, 0)
        per_file_counters[fname] = cp_offset

        print(f"[{protocol}] {fname}: starting at record {cp_offset}")

        tested_in_this_file = cp_offset

        for idx, line in enumerate(open(filepath, "r", encoding="utf-8", errors="replace")):
            if shut_down.is_set():
                break

            stripped = line.strip()
            if not stripped:
                continue

            if idx < cp_offset:
                tested_in_this_file += 1
                continue  # skip already-tested lines

            # Hand off to worker via queue - blocks when full (natural backpressure)
            task_queue.put((fname, stripped))
            tested_in_this_file += 1
            per_file_counters[fname] = tested_in_this_file

            # Periodic checkpoint save
            if tested_in_this_file % 50 == 0:
                maybe_checkpoint()

        print(f"  {fname} done: {tested_in_this_file - (cp_offset or 0)} lines dispatched")

    print("\nWaiting for remaining tasks to finish...")

    # Wait for all queued work to complete
    task_queue.join()

    # Shut down workers with poison pills
    for _ in range(workers):
        task_queue.put(None)

    executor.shutdown(wait=True)

    # Final checkpoint save
    with lock:
        cp_data = dict(per_file_counters)
    save_checkpoint(protocol, cp_data)

    # Print summary
    elapsed = time.time() - start_time
    with lock:
        total_working = sum(v["working"] for v in stats.values())
        total_failed = sum(v["failed"] for v in stats.values())

    print(f"\n[{protocol}] Summary:")
    print(f"  Working: {total_working}  Failed: {total_failed}")
    if elapsed > 0:
        print(f"  Time: {elapsed:.1f}s")

    for fname, s in stats.items():
        if s["working"] > 0 or s["failed"] > 0:
            total = s["working"] + s["failed"]
            pct = (s["working"] / total * 100) if total else 0
            print(f"  {fname}: {s['working']}/{total} working ({pct:.1f}%)")


def clear_working_folder(protocol):
    """Delete all .txt files in Working/ directory."""
    working_dir = BASE_DIR / protocol / "Working"
    if working_dir.exists():
        for fpath in working_dir.glob("*.txt"):
            fpath.unlink()


def main():
    """Parse args and launch testing."""
    from argparse import ArgumentParser

    parser = ArgumentParser(description="Resume-capable proxy tester")
    parser.add_argument(
        "--protocol", default="all",
        help="Protocol to test: http, https, socks4, socks5, other, all (default: all)",
    )
    parser.add_argument(
        "--workers", type=int, default=50,
        help="Number of concurrent worker threads (default: 50)",
    )
    parser.add_argument(
        "--timeout", type=int, default=8,
        help="Timeout per proxy test in seconds (default: 8)",
    )
    parser.add_argument(
        "--reset", action="store_true",
        help="Clear checkpoints and Working/ folders to start fresh",
    )
    args = parser.parse_args()

    protocols = [args.protocol] if args.protocol != "all" else PROTOCOLS_ORDER

    if args.reset:
        # Reset mode: clear everything and exit — do NOT start testing
        for protocol in protocols:
            clear_checkpoint(protocol)
            clear_working_folder(protocol)
            print(f"[RESET] Cleared {protocol}/Working/ and checkpoint.")
        return

    # Normal run mode: test everything
    for protocol in protocols:
        if shut_down.is_set():
            print("[INFO] Aborting.")
            break

        process_protocol(protocol, args.workers, args.timeout)

    print("\n[DONE] All protocols tested.")


if __name__ == "__main__":
    main()
