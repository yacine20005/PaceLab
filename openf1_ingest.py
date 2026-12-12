#!/usr/bin/env python3
"""Download one historical OpenF1 response without transforming it."""

import argparse
import fcntl
import json
import os
from pathlib import Path
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from uuid import uuid4


ENDPOINTS = ("sessions", "drivers", "laps", "stints", "car_data", "weather", "race_control", "pit")
DRIVER_ENDPOINTS = {"drivers", "laps", "stints", "car_data", "pit"}
RAW_DIR = Path(__file__).resolve().parent / "data" / "raw"
INTERVAL = 2.1  # At most 29 requests per minute across cooperating CLI processes.


def positive_int(value):
    """Parse a strictly positive integer for an argparse option.

    Args:
        value: String supplied on the command line.

    Returns:
        The parsed positive integer.

    Raises:
        argparse.ArgumentTypeError: If the value is not a positive integer.
    """
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("expected a positive integer") from exc
    if number <= 0:
        raise argparse.ArgumentTypeError("expected a positive integer")
    return number


def wait_for_request(raw_dir):
    """Space requests across cooperating processes using a file lock.

    Args:
        raw_dir: Directory containing the shared rate-limit file.

    Side effects:
        Creates the directory if needed, waits while holding an exclusive lock,
        and updates the file with the current request timestamp.
    """
    raw_dir.mkdir(parents=True, exist_ok=True)
    with (raw_dir / ".openf1-rate-limit").open("a+", encoding="ascii") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        lock.seek(0)
        previous = lock.read().strip()
        if previous:
            elapsed = time.time() - float(previous)
            time.sleep(min(INTERVAL, max(0, INTERVAL - elapsed)))
        lock.seek(0)
        lock.truncate()
        lock.write(str(time.time()))
        lock.flush()


def save_response(path, content, force):
    """Atomically save raw response bytes.

    Args:
        path: Destination file path.
        content: Unmodified bytes to write.
        force: Whether to replace an existing destination.

    Raises:
        FileExistsError: If the destination exists and force is false.
        OSError: If creating, writing, linking or replacing the file fails.

    Side effects:
        Creates parent directories and writes a temporary file before publishing
        it at the destination. Removes the temporary file afterward.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_name(f".{path.name}.{uuid4().hex}.part")
    created = False
    try:
        with pending.open("xb") as file:
            created = True
            file.write(content)
        if force:
            os.replace(pending, path)
        else:
            os.link(pending, path)
    finally:
        if created:
            pending.unlink(missing_ok=True)


def ingest(session, endpoint, driver=None, force=False, raw_dir=RAW_DIR):
    """Download and validate one historical OpenF1 response.

    Args:
        session: Positive OpenF1 session key.
        endpoint: Supported OpenF1 endpoint name.
        driver: Optional positive driver number for a supported endpoint.
        force: Whether to replace an existing destination.
        raw_dir: Root directory where raw responses and the rate-limit file live.

    Returns:
        A tuple of the destination path and the number of records saved.

    Raises:
        ValueError: If arguments or the JSON response are invalid.
        FileExistsError: If the destination exists and force is false.
        OSError: If the network request or file operation fails.

    Side effects:
        Waits for the rate limit, makes an HTTP request, and saves the response.
    """
    if session <= 0 or endpoint not in ENDPOINTS or (driver is not None and driver <= 0):
        raise ValueError("invalid session, endpoint or driver")
    if driver is not None and endpoint not in DRIVER_ENDPOINTS:
        raise ValueError(f"driver filter is not available for {endpoint}")

    filename = f"driver_{driver}.json" if driver is not None else "all.json"
    destination = raw_dir / f"session_{session}" / endpoint / filename
    if not force and destination.exists():
        raise FileExistsError(f"{destination} already exists; use --force to replace it")

    params = {"session_key": session}
    if driver is not None:
        params["driver_number"] = driver
    url = f"https://api.openf1.org/v1/{endpoint}?{urlencode(params)}"
    wait_for_request(raw_dir)
    with urlopen(Request(url, headers={"Accept": "application/json", "User-Agent": "pitwall-f1-2026/1.0"}), timeout=30) as response:
        content = response.read()

    def reject_constant(value):
        """Raise ValueError for a non-standard JSON constant such as NaN.

        Args:
            value: The constant supplied by the JSON parser.
        """
        raise ValueError(f"invalid JSON constant: {value}")

    try:
        payload = json.loads(content, parse_constant=reject_constant)
    except (UnicodeDecodeError, ValueError) as exc:
        raise ValueError(f"invalid JSON response: {exc}") from exc
    if not isinstance(payload, list) or any(not isinstance(item, dict) for item in payload):
        raise ValueError("invalid OpenF1 format: expected a list of objects")
    try:
        save_response(destination, content, force)
    except FileExistsError as exc:
        raise FileExistsError(f"{destination} already exists; use --force to replace it") from exc
    return destination, len(payload)


def main(argv=None):
    """Run the ingestion command-line interface.

    Args:
        argv: Argument strings without the program name, or None for sys.argv.

    Returns:
        Exit status 0 on success or 1 for a handled request or file error.
        Argument parsing errors raise SystemExit.

    Side effects:
        Performs ingestion and prints the result or error to the console.
    """
    parser = argparse.ArgumentParser(
        description="Download one targeted historical OpenF1 response to data/raw (one request, no automatic retry).",
        epilog="Example: python3 openf1_ingest.py --session 1234 --endpoint laps --driver 1",
    )
    parser.add_argument("--session", required=True, type=positive_int, help="numeric OpenF1 session_key")
    parser.add_argument("--endpoint", required=True, choices=ENDPOINTS)
    parser.add_argument("--driver", type=positive_int, help="optional numeric driver_number")
    parser.add_argument("--force", action="store_true", help="explicitly replace the existing file")
    args = parser.parse_args(argv)
    try:
        destination, count = ingest(args.session, args.endpoint, args.driver, args.force)
    except HTTPError as exc:
        print(f"HTTP error {exc.code}: {exc.reason}", file=sys.stderr)
        exc.close()
        return 1
    except (URLError, TimeoutError, OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(f"{destination}: {count} record(s)" + (" (empty response)" if not count else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
